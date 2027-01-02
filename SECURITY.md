# Security

## Reporting a problem

Please report security problems **privately**, not in a public issue:

1. Open the repository's **Security** tab on GitHub.
2. Click **Report a vulnerability** and fill in the form.

Only the maintainers can see the report. Include:

- what the problem is and what someone could do with it;
- the steps to reproduce it, against a copy you run yourself where you can;
- the version or commit you tested.

We aim to answer within 7 days, and we will tell you when it is fixed. If you would like to be
credited in the fix, say so.

## What is in scope

- The code in this repository.
- The hosted service at https://ackgate.vercel.app and its API.

Especially welcome: anything that lets one organization see or change another's data, gets round
an approval, reveals a stored secret, or lets someone act as another person.

## Please don't

- touch data that isn't yours, or keep any you come across;
- run tests that slow down or stop the hosted service for others (no load or denial-of-service
  tests);
- send spam or use social engineering on people.

Research done in good faith, within these rules, will not be reported to anyone.

## Supported versions

Only the latest `main` is supported, and fixes go there.
