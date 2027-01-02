# Contributing to Ackgate

Thank you for helping. Ackgate runs AI agents that ask a person before they do anything that
matters, so every change has to keep that promise.

## Before you start

- **For anything bigger than a small fix, open an issue first.** That way nobody spends a week
  on something that doesn't fit the plan (`docs/product-plan.md`).
- **Security problems go through [SECURITY.md](SECURITY.md)**, never a public issue.
- **Read `CLAUDE.md`.** It lists the project's rules: tenant isolation, secrets, audit entries,
  approvals and how things look. Pull requests that break one of them are not merged.

## Making a change

1. Run the app with Docker as the README describes.
2. Make one change per branch and one pull request per change.
3. Write the test first and watch it fail, then make it pass. Integration tests run against a
   real Postgres, not mocks.
4. Run all the checks before you open the pull request:

   ```powershell
   .\scripts\check.ps1          # add -E2E for the browser tests
   ```

5. Say in the pull request what changed, why, and how you tested it.

A change to a database model needs a migration. A new organization page must fit a 360 px phone
and pass the accessibility scan.

## Licence and sign-off

Ackgate is licensed under the GNU Affero General Public License, version 3 only
([LICENSE](LICENSE)). Your contribution is licensed the same way.

Every commit must be signed off to confirm the Developer Certificate of Origin below. Add the
sign-off with `git commit -s`, which appends a line like this:

```
Signed-off-by: Your Name <you@example.com>
```

Use your real name and an address you can be reached at. The sign-off is public and stays in the
project's history.

```
Developer Certificate of Origin
Version 1.1
Copyright (C) 2004, 2006 The Linux Foundation and its contributors.
Everyone is permitted to copy and distribute verbatim copies of this
license document, but changing it is not allowed.
Developer's Certificate of Origin 1.1
By making a contribution to this project, I certify that:
(a) The contribution was created in whole or in part by me and I
    have the right to submit it under the open source license
    indicated in the file; or
(b) The contribution is based upon previous work that, to the best
    of my knowledge, is covered under an appropriate open source
    license and I have the right under that license to submit that
    work with modifications, whether created in whole or in part
    by me, under the same open source license (unless I am
    permitted to submit under a different license), as indicated
    in the file; or
(c) The contribution was provided directly to me by some other
    person who certified (a), (b) or (c) and I have not modified
    it.
(d) I understand and agree that this project and the contribution
    are public and that a record of the contribution (including all
    personal information I submit with it, including my sign-off) is
    maintained indefinitely and may be redistributed consistent with
    this project or the open source license(s) involved.
```
