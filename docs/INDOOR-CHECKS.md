# K52-rc1 · Local candidate evidence

See [the bilingual package guide](INDOOR.md). This is a portable synthetic workbench. No stable runtime changes or public release.

| Item | Result |
|---|---|
| Independent builds | Windows and Ubuntu WSL x64 on the same host volume, 84,192 bytes, SHA-256 `316316a5808bd335202214d47969a94f39f69e9d7b2af97e4313d8966dffa54b` |
| Kinet-Indoor.pyz | `c6511261d48166e60fc226b4f9f2385a36d315280a43ec591746b9515c0ad4e7` |
| Inventory | 20 CycloneDX 1.5 file components including nested application modules, byte hashes compared. LICENSE, MIT fixture terms, NOTICE, checksum list. External Python and optional Tk provided by host. Unsigned. |
| CLI outputs | Six byte-identical files across Windows and Linux. Plain and reader history both have 0 features. Separate book has 2 eligible, 3 after late confirmations and withdrawal, then 0 on suspension. |
| Safety | Both platforms refused overwrite, wrong scope, history as evidence and mismatch on reopen. Copied inputs stayed byte-identical. Simulated flush failure cleaned staging. Disposable child stopped after flush before publication left only a partial file. Retry produced expected bytes. No physical power-cut result. |
| Windows Tk | Loaded modules from extracted PYZ. Actual mapped widgets with test paths substituted for native file dialogs. Consent, tab change, cancellation, foreign history refusal, restart, recheck and export matched CLI. |
| Legacy | Four outputs refused at each of Kinet exchange 0.10, observations 0.11 and Desk 0.12. Three older inputs refused by both candidate routes. All tests against pinned retained artifacts. No upgrade or migration. |
| Limits | WSL reported an invalid configuration key on startup. No settings changed. No independent Linux desktop, ARM GUI, native chooser or upstream runtime test. No devices, private inputs, remote tools or automated authorization. |

Use fresh destinations. The trial extracts and executes the supplied archive. Only use your locally built and independently checked candidate. The optional legacy check requires the retained verified version cache.

```text
python -I -B -S tools/build_indoor.py candidate.zip
python -I -B -S tools/indoor_trial.py candidate.zip checks --tk
python -I -B -S tools/indoor_legacy.py CACHE checks legacy
```

Omit --tk on headless Linux. Old-package negative probes are distinct from historical delivery proofs. A digest does not certify accuracy, a new authorization, identity, live handoff or the newest branch. The trial cache contains no real observations.

## Independent retest

[First hosted run](https://github.com/Zeruik/Kinet/actions/runs/52456163708) caught a test assumption. The scanner probe expected the word subject in every fixture. The new synthetic room journal has reader and session fields instead. The revised test checks that each term occurs first, tests both indoor fields and retains the exchange fixture probe. It checks an absent term separately. Scanner policy, sample bytes and portable ZIP remain unchanged. See [the bilingual entry guide](INDOOR-START.md).
