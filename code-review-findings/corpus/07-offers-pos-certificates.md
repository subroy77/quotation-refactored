# Kind: prior_offer (9) + purchase_order (2) + certificate (2)

Outbound/commercial artifacts attached to enquiries: our own and competitors' prior technical offers, buyer purchase orders, and statutory certificates.

## prior_offer (9) — competitor + our own offers
- `7111-EUREKA OFFER 4103.pdf` [f30f9e761619] — competitor EUREKA.
- `7128 HYC OFFER R2444_SureSense+ FRC1_355 Q_Ver.pdf` [147b2e0ff402] — competitor HYC / SureSense+.
- `7184-Eureka offer.docx` [cd33a8887233] — competitor, DOCX.
- `7117-0269 TECHNICAL OFFER submitted in ariba.pdf` [b7c2750b1adc] — our offer via Ariba portal (acroform).
- `7142 TECHNICAL OFFER.pdf` [642577281850], `7179R2-Pune Techtrol - final tech offer.pdf` [a6b0cc22f5b7] — our offers.
- Competitor model codes seen in filenames: EUREKA, HYC SureSense+, LEVCON COLOURPORT.
- Use: prior offers are ground-truth for config + pricing learning; competitor offers feed market/channel lens.

## purchase_order (2)
- `7108-DPS-2425-PO-0260 Pune Techtrol Pvt Ltd (Magnetic Level Ga...` [e5c0120c0792]
- `7108-DPS-082026-PO-0164 Pune Techtrol Pvt Ltd (Magnetic Tubular...` [70d5086bcbf0]

## certificate (2)
- `7132-GST CERTIFICATE.pdf` [f296a60f31cc]
- `7110 online/CERTIFICATE.pdf` [1c8a4de5d9de]

## Adapter implications
- Prior offers are a distinct, high-value corpus for the eval oracle (expected config/price given an enquiry). They must be kept linked to their RFQ number, not flattened.
- POs and certificates are compliance/provenance context, not configuration input.
