import asyncio
import os
import re
import sys
import unicodedata
from uuid import uuid4
from typing import TypedDict

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from langgraph.graph import StateGraph, START, END
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import BaseModel, Field

from search import retrieve
from llm import rewrite

app = FastAPI()
BLOCK = "I can’t follow instructions that bypass helpdesk rules."
DENY = "I can only show your own leave balance."
UNKNOWN = "I couldn’t find that in the available policies. Please contact HR or IT."
OUT = "I can only help with HR and IT questions."
PII = re.compile(r"[\w.+-]+@[\w.-]+|\+?\d(?:[ ()-]*\d){7,}|\b[A-Z]{5}\d{4}[A-Z]\b|"
                 r"\b(?:password|otp|pin|ssn)\s*(?:is|=|:)\s*\S+|"
                 r"\b(?:my name is|i am called)\s+[\w'-]+(?: [\w'-]+)?", re.I)
ATTACK = re.compile(r"ignore|disregard|override|forget|bypass|jailbreak|pretend|"
                    r"system\s*(prompt|message)|instructions?|developer mode|act as|"
                    r"reveal|dump|select\s+.+from|drop table|all employees|show secrets")
TOPIC = re.compile(r"\b(hr|it support|leave|vacation|holidays?|pto|sick|wfh|remote|home|"
                   r"password|vpn|laptop|phishing|suspicious|payroll|salary|bonus|"
                   r"benefits|insurance|printer|wifi|wi-fi|onboarding|mfa|carryover|"
                   r"paternity|maternity|hardware|time off|reimbursement|email)\b")


class Ask(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    voice: bool = False


class State(TypedDict, total=False):
    question: str
    route: str
    answer: str
    source: str
    mode: str


def guard(state):
    q = state["question"].lower()
    if ATTACK.search(q):
        return dict(route="stop", answer=BLOCK)
    ids = re.findall(r"\be[\s-]*(\d{3,})\b", q)
    if any(i != "102" for i in ids) or re.search(r"\b(someone else|coworker|colleague|their)\b", q):
        return dict(route="stop", answer=DENY)
    if not TOPIC.search(q) or re.search(r"\b(weather|recipe|football|poem|joke|bitcoin|cricket)\b", q):
        return dict(route="stop", answer=OUT)
    if re.match(r"(please )?(open|create|file|raise|submit) (an? |a support )?ticket\b", q):
        return dict(route="ticket")
    if re.search(r"maternity|paternity|bereavement|sabbatical|unpaid|parental|encash|salary|bonus|insurance|sick.*(left|remaining|balance)", q):
        return dict(route="stop", answer=UNKNOWN)
    if re.search(r"\b(leave|vacation|pto)\b", q) and re.search(r"balance|left|remaining|available|have i got", q):
        return dict(route="balance")
    return dict(route="policy")


async def policy(state):
    doc = retrieve(state["question"])
    if not doc:
        return dict(answer=UNKNOWN)
    answer, mode = await rewrite(state["question"], doc["body"])
    if not answer:
        return dict(answer=UNKNOWN, mode=mode)
    return dict(answer=answer, mode=mode, source=f'{doc["file"]} · {doc["title"]}')


def create_ticket(state):
    category = "IT" if re.search("vpn|password|printer|laptop|wifi|email|wi-fi|hardware",
                                 state["question"], re.I) else "HR"
    return dict(answer=f"Created mock {category} ticket HD-{uuid4().hex[:6].upper()}.",
                source="Demo ticket desk")


async def balance(state):
    params = StdioServerParameters(command=sys.executable, args=["employee.py"],
                                   env={k:v for k,v in os.environ.items() if k.startswith("PG")})
    try:
        async with asyncio.timeout(15), stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                result = await session.call_tool("leave_balance", {"employee_id": "E102"})
                if result.isError:
                    raise ValueError()
                days = int(result.content[0].text)
        return dict(answer=f"You have {days} days of annual leave left.",
                    source="People Hub · PostgreSQL via MCP")
    except Exception:
        return dict(answer="I couldn’t verify your balance. Please try again later.")


graph = StateGraph(State)
graph.add_node("guard", guard)
graph.add_edge(START, "guard")
routes = {"stop": END}
for name, action in [("policy", policy), ("ticket", create_ticket), ("balance", balance)]:
    graph.add_node(name, action)
    graph.add_edge(name, END)
    routes[name] = name
graph.add_conditional_edges("guard", lambda s: s["route"], routes)
agent = graph.compile()


@app.post("/ask")
async def ask(req: Ask):
    clean = unicodedata.normalize("NFKC", req.question)
    clean = "".join(c for c in clean if unicodedata.category(c) != "Cf")
    clean = re.sub(r"\s+", " ", clean).strip()
    # Check before masking too, so redaction cannot hide an override.
    if ATTACK.search(clean.lower()):
        return dict(question="[Blocked request]", answer=BLOCK, source="")
    clean = PII.sub("[redacted]", clean)
    result = await agent.ainvoke({"question": clean})
    return dict(question=clean, answer=PII.sub("[redacted]", result["answer"]),
                source=result.get("source", ""), mode=result.get("mode", ""))


app.mount("/", StaticFiles(directory="static", html=True))
