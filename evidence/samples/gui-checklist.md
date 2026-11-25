# CMMC enclave: manual configuration checklist

Tenant: **Test Tenant (simulated)** (cmmc-demo.example.com), enclave OU `/CUI Enclave`

Google's APIs can't write these settings today. Set each one in the Admin console, then tick
it. Values come from the same baseline as the automated settings, with this tenant's approved
overrides applied. Rendered by `just checklist`; don't edit by hand.

## Manual settings

- [ ] **2-Step Verification**
  - Set: Enforcement On for the CUI Enclave OU; methods limited to security keys and passkeys
  - Where: Security > Authentication > 2-step verification
  - Control: IA.L2-3.5.3. Source: [CMMC-IG p63] path and enforcement; methods: [PoC scope] phishing-resistant MFA
- [ ] **Password management**
  - Set: Enforce strong password; minimum length 15; enforce at next sign-in
  - Where: Security > Authentication > Password management
  - Control: IA.L2-3.5.7. Source: [CMMC-IG p66-67] path and options; length: [PoC scope], set per SSP
- [ ] **Google session control**
  - Set: Web session duration 12 hours
  - Where: Security > Access and data control > Google session control
  - Control: AC.L2-3.1.11. Source: [CMMC-IG p29 "Google Session Terminate"]; duration: [PoC scope], set per SSP
- [ ] **Multi-party approval for sensitive admin actions**
  - Set: On (needs 2+ super admins): protects 2SV, session control and DWD changes
  - Where: Security > Authentication > Multi-party approval settings
  - Control: CM.L2-3.4.3. Source: [CMMC-IG p51]. (verify) Policy API may list multi_party_approval as writable: automate if so
- [ ] **Third-party app access (API controls)**
  - Set: Don't allow users to access third-party apps; trust only reviewed apps
  - Where: Security > Access and data control > API controls > Settings
  - Control: AC.L1-3.1.20. Source: [CMMC-IG p37]
- [ ] **Context-Aware Access**
  - Set: Gmail and Drive for the CUI Enclave OU require a managed, encrypted device
  - Where: Security > Access and data control > Context-Aware Access
  - Control: IA.L1-3.5.2. Source: [CMMC-IG p62; p21 combine with DLP]. Also why chrome_policy binds: managed Chrome only
- [ ] **Chrome Browser Cloud Management enrollment**
  - Set: Every browser used for the enclave enrolled, so chrome_policies apply
  - Where: Devices > Chrome > Managed browsers
  - Control: CM.L2-3.4.2. Source: [CMMC-IG p150 "Chrome Policies for Users or Browsers"]
- [ ] **Drive sharing outside the organization**
  - Set: Off for the CUI Enclave OU
  - Where: Apps > Google Workspace > Drive and Docs > Sharing settings
  - Control: AC.L2-3.1.3. Source: [PoC scope] CUI stays inside the enclave. Policy API: drive_and_docs.external_sharing is read-only
- [ ] **Google Drive for desktop**
  - Set: Off for the CUI Enclave OU
  - Where: Apps > Google Workspace > Drive and Docs > Google Drive for desktop
  - Control: AC.L2-3.1.3. Source: [PoC scope] no CUI synced to endpoint disks. Policy API: not writable
- [ ] **Gmail compliance footer**
  - Set: Append a CUI handling notice to outbound mail from the CUI Enclave OU
  - Where: Apps > Google Workspace > Gmail > Compliance > Append footer
  - Control: AC.L2-3.1.3. Source: [PoC scope] marking reminder. Gmail settings are read-only in the Policy API
- [ ] **Classification labels for Gmail**
  - Set: Labels turned on for Gmail; CUI label available to the CUI Enclave OU
  - Where: (verify) Security > Access and data control > Data classification
  - Control: AC.L2-3.1.3. Source: [CMMC-IG p21 "Gmail DLP & automatic classification labels (beta)"]

## Applied automatically (`just apply`, no action needed)

- Chrome policies on `/CUI Enclave`: UrlBlocking, ForceEphemeralMode, DownloadRestrictions, PrintingEnabled
- Drive classification label: **CUI**, published
- DLP rule: **CUI - label and restrict**

## Approved deviations

None: this tenant matches the baseline.
