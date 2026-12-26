# Known limitations and deliberately disabled workflows

This repository is a development/research build. A passing test suite is not a clinical or production-readiness claim.

## Workflows disabled until their safety requirements are complete

- **Ordering and payment are out of scope.** The pharmacy is an availability-only catalogue. It shows in-stock medicines and patient-specific active prescription matches; it does not display prices, accept orders or reserve stock.
- **Doctor account setup is local.** An administrator creates a demo doctor account and sets its initial password directly. No email invitation or password-reset email is sent.

## External integrations

- The email service is a development stub. It does not deliver email and intentionally does not log recipients, message bodies, patient details, or reset tokens.
- Google OAuth requires real provider credentials and callback URLs. Session-bound one-time state is enforced, but live provider round-trip tests still require configured Google credentials.

## AI and OCR

- No local LLM is activated in the app. The 1.5B candidate exceeded the original small-memory target and failed an ambiguous-OCR safety check; the 0.5B experiment also failed safety evaluation.
- Handwriting OCR is not approved for clinical use. The full paired 744-image evaluation of the earlier TrOCR checkpoint achieved 5.38% exact word matches and 94.62% word error rate. The checkpoint predates the deduplication audit. A separate 78-class CNN achieved 47.3% top-1 and 76.5% top-5 on the clean test split. Neither model is integrated; neither may populate prescription fields.
- The OCR dataset is a Lance conversion of the Kaggle Doctor's Handwritten Prescription BD dataset, not RxHandBD. Its Hugging Face card declares ODbL v1.0; source images remain subject to original authors' rights. Exact-image leakage and three conflicting-label image hashes were found; a deduplicated manifest is used for new experiments. Do not redistribute the dataset, model or derivatives until attribution and ODbL/content rights are reviewed.

## Deployment

- The app is bound to loopback on the Oracle development VM and is not publicly exposed. No Git commit, push, or public deployment has been performed.
- The database uses a persistent development volume. Local daily backups, checksum verification, a disposable restore drill, and five-minute health monitoring are implemented. Off-site disaster recovery, production secrets management, and a reviewed external reverse-proxy/TLS setup remain future work.

## Open dependency advisory

The 2026-12-23 dependency audit reports Pillow 13.0.0 affected by CVE-2026-137940 (medium): a crafted mode-I TIFF can crash code that invokes ImageMath integer division/modulo with the INT32_MIN / -1 case. The current upstream advisory lists no patched PyPI release yet. Ease Health does not use ImageMath; the OCR decoder now allowlists JPEG/PNG/WebP before decoding (TIFF is rejected) and bounds PDF page rendering. The dependency scanner will continue to report the package until an upstream fixed release is available and pinned. Do not interpret this mitigation as a clean dependency audit.
