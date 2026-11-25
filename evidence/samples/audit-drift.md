# Drift audit: Test Tenant (simulated)

- Tenant: cmmc-demo.example.com, enclave OU `/CUI Enclave`
- Run (UTC): 2026-11-25T14:57:23Z
- Result: **DRIFT FOUND: 2 item(s)**
- Fix: `just check` previews the correction, `just apply` makes it.

## Drift

| Area | Setting | Live | Baseline |
|---|---|---|---|
| Chrome policy | `chrome.users.DownloadRestrictions.safeBrowsingDownloadRestrictions` | `"NO_SPECIAL_RESTRICTIONS"` | `"BLOCK_ALL_DOWNLOAD"` |
| DLP rule | `action` | `{"driveAction": {"applyLabels": {"labelDelta": [{"labelId": "9f7201c351a645b69cfd"}]}, "restrictCopyPrintDownload": {"scope": "VIEWERS_AND_COMMENTERS"}}}` | `{"driveAction": {"restrictCopyPrintDownload": {"scope": "ALL_COLLABORATORS"}, "applyLabels": {"labelDelta": [{"labelId": "9f7201c351a645b69cfd"}]}}}` |

## Approved deviations

None.

## CISA ScubaGoggles

Not run: `scubagoggles_enabled` is false for this tenant (simulated tenant; ScubaGoggles needs a real one).
