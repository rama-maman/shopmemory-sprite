import os, sys, tempfile
os.environ["SHOPMEMORY_DATA"] = tempfile.mktemp(suffix=".json")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import app

s = app.load()
assert app.remember(s, "David owes $40")[0]
s = app.load()  # reload from disk = survives sleep/wake
assert s["debts"]["David"] == 40.0, s
assert app.remember(s, "Sarah owes $25")[0]
assert app.remember(s, "Sarah paid $10")[0]
s = app.load(); assert s["debts"]["Sarah"] == 15.0 and s["cash"] == 10.0, s
assert app.remember(s, "stock rice 12")[0]
assert app.remember(s, "sold rice $5")[0]
s = app.load(); assert s["stock"]["rice"] == 11 and s["cash"] == 15.0, s
assert app.remember(s, "correct David to $35")[0]
s = app.load(); assert s["debts"]["David"] == 35.0
assert app.remember(s, "forget David")[0]
s = app.load(); assert "David" not in s["debts"] and len(s["trail"]) == 7
assert not app.remember(s, "hello there")[0]
print("OK", app.summary(s).replace("\n", " | "))
