# Suggest a change

Corrections are welcome, above all when Google, Meta or a CRM changes a rule.

## What we need

Open an issue with:

1. The sentence, table row or file that is wrong
2. What it should say
3. A link to an **official** page that says so: the platform's developer docs or help center

We don't use blog roundups or screenshots as proof.

**Never post real leads, click IDs, access tokens, account IDs or patient data in an issue.**

## Changing the code

1. Keep it free of dependencies: Python 3.10+ standard library, and plain JavaScript.
2. `send_back/` must stay a dry run. A test fails if network code is added.
3. If you change the demo data, edit `example/make_data.py`, run it, then update the numbers in the README.
4. Run all the tests before you open a pull request:

```bash
node --test capture/attribution.test.js
python3 -m unittest discover -s example
python3 -m unittest discover -s send_back
```
