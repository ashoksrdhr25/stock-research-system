# Google Sheets setup

The repository does not contain a Google capture client. Native creation and
readback require an authenticated external capability. The unqualified public-v2
release candidate can verify a hash-bound envelope around separately captured
provider request/response bytes; it cannot manufacture those bytes, prove
provider authenticity, or claim production authority. See
[local orchestration](LOCAL_ORCHESTRATION.md#provider-readback-envelope).

The repository creates and audits a local workbook, but a full release requires
a native Google Sheet and a successful readback. Google access is supplied by
the operator through Codex; it is not bundled with the repository.

## Required permission

Connect a Google account that can:

- create a native Google Sheet in the intended Drive location;
- write values and formulas;
- inspect spreadsheet metadata and tab order;
- read back exact ranges, formulas, and values; and
- obtain the resulting private URL for the release manifest and Site.

When Business Drivers V2 is produced, the account must also be able to create
and verify a second native Driver Sheet.

Use a dedicated private Drive folder when possible. Start with the least access
that still permits creation and verification. The system does not require
access to unrelated Drive files.

## Preflight

Before research, ask Codex to confirm that the relevant Google Drive/Sheets
capabilities are available without creating a file:

```text
Check whether you can create, write, and read back a native Google Sheet in my
selected private Drive location. Do not begin stock research and do not create
a test file. Tell me which permission is missing, if any.
```

If your connector cannot establish capability without a test write, decide
explicitly whether to authorize a disposable private test Sheet and remove it
yourself afterward.

## What the workflow does

For a run without Business Drivers V2, the workflow:

1. freezes and hashes the canonical research packet;
2. generates the fixed 14-tab workbook;
3. audits formulas, cached values, formats, source bindings, and control checks;
4. creates a native Google Sheet;
5. reads back the exact tab order, required formulas, values, and sentinels;
6. binds the spreadsheet URL, verification time, packet hash, workbook hash,
   and readback evidence to the run; and
7. allows Sites rendering only after verification succeeds.

When packet 1.9 contains validated Business Drivers V2, the order is
intentionally stricter:

1. freeze the economic Driver model and hash without external delivery
   identity;
2. build and directly audit the local 9-tab Driver XLSX;
3. record its byte hash as `driverWorkbookSha256` and the compatibility
   `sourceWorkbookSha256` (never the main-workbook hash);
4. create the native Driver Sheet and read back the audit-derived tabs,
   literal/formula policies, formulas, values, and checks;
5. add the verified Driver delivery binding to the final canonical packet;
6. generate and audit the fixed 14-tab main workbook from that final packet;
7. create and verify the native main Sheet; and
8. allow Sites rendering only after every required Sheet is verified.

The 9-tab XLSX cannot contain its own byte hash: the audit computes that hash
only after export. Native observations prove the imported model surface; the
separate local artifact hash proves which XLSX bytes were supplied to the
external adapter. A declared coverage gap does not require or permit a
placeholder Driver Sheet.

## What does not count

None of the following satisfies the native-Sheet gate:

- an `.xlsx` file on disk;
- an uploaded workbook that was not converted and read back;
- a screenshot or CSV export;
- a Sheet created from a different packet or run;
- a link that the connected account cannot reopen; or
- manual assurance that the formulas look right.

If creation or readback fails, the run records `blocked_external` and its last
completed state. Repair the permission or quota and resume that run. Do not
start a duplicate run just to bypass the gate.

## Sharing and privacy

- Keep generated Sheets restricted unless you intentionally choose a broader
  audience.
- Review both the main Sheet and Driver Sheet permissions; they are separate
  files.
- Do not commit their URLs or identifiers to a public repository.
- Do not place OAuth tokens, cookies, service-account keys, or connector state
  in the canonical packet or Site data.
- Revoke connector access when it is no longer needed.

The Sites report links to the verified Sheets, so Site readers receive only the
access independently granted on each Google file. A private Site does not make
an externally shared Sheet private, and a private Sheet does not restrict an
otherwise public Site.
