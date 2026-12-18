CREATE TABLE balances(employee_id text PRIMARY KEY, days integer CHECK(days >= 0));
INSERT INTO balances VALUES ('E102',12),('E103',8);
CREATE ROLE desk_reader LOGIN PASSWORD 'demo_reader';
GRANT SELECT ON balances TO desk_reader;
