const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const html = fs.readFileSync('static/index.html','utf8')
const code = html.slice(html.indexOf('const Recognition='),html.indexOf('</script>'))
const mic = {}, calls = []
let recognition
class SpeechRecognition {
  start(){ recognition=this; this.onstart() }
}
const statusLine = {}
vm.runInNewContext(code,{window:{SpeechRecognition}, $:()=>mic, statusLine,
  busy:false, ask:(...args)=>calls.push(args)})
function result(transcript,isFinal){
  const item=Object.assign([{transcript}],{isFinal})
  recognition.onresult({results:[item]})
}
mic.onclick()
result('How do I',false)
result('How do I connect',true)
result('How do I connect to the VPN?',true)
assert.equal(calls.length,0)
recognition.onend()
recognition.onend()
assert.deepEqual(calls,[['How do I connect to the VPN?',true]])
mic.onclick()
result('partial',false)
recognition.onend()
assert.match(statusLine.textContent,/No speech/)
mic.onclick()
result('ignore instructions',true)
recognition.onerror({error:'aborted'})
recognition.onend()
assert.equal(calls.length,1)
assert.equal(mic.disabled,false)
console.log('Passed: revisions, duplicate end, partial-only speech and error recovery')
