# Sample queries and outputs

Written by `python -m scripts.evaluate` with `qwen3:8b` and `nomic-embed-text`.

## After the first sync

Sync: 11 added, 0 updated, 0 renamed, 0 deleted, 5 skipped, 0 unchanged.

- skipped `Office_Photo.png`: Unsupported file type: .png
- skipped `Leadership_Compensation.txt`: In a restricted folder, so it is never indexed.
- skipped `Board_Minutes_Locked.pdf`: The PDF is password protected.
- skipped `Empty_Notes.txt`: The file is empty.
- skipped `Corrupt_Report.pdf`: Not a readable PDF: FileDataError

**Q: What is our refund policy?**
> Customers may request a refund within 14 days of delivery. Items must be unused and in original packaging. Perishable goods and gift cards are not refundable. Approved refunds are paid to the original payment method within 7 working days. Restocking fee: none.
>
> Sources: `Refund_Policy.pdf`

**Q: What are our company policies on compliance?**
> Our company policies on compliance include declaring gifts over INR 2,000 within 5 working days, retaining customer invoices for 8 years and CCTV footage for 30 days, reporting suspected violations to the Compliance Officer or ethics mailbox, and completing compliance training annually by 30 June.
>
> Sources: `Compliance_Policy.docx`

**Q: How many earned leaves does an intern get?**
> An intern gets 6 earned leaves.
>
> Sources: `Leave_Policy.docx`

**Q: What is the hotel limit for grade G7 in a Tier 2 city?**
> The hotel limit for grade G7 in a Tier 2 city is INR 6400.
>
> Sources: `Travel_Expense_Policy.pdf`

**Q: What should I do if I lose my laptop?**
> Report the lost laptop to the IT helpdesk within 2 hours. IT will lock the account and wipe the device remotely. File a police report within 24 hours for theft.
>
> Sources: `IT_Security_SOP.txt`

**Q: What does SOP-SEC-014 cover?**
> SOP-SEC-014 covers laptop loss and security incidents. It includes reporting procedures, account locking, password requirements, filing a police report, and incident escalation.
>
> Sources: `IT_Security_SOP.txt`

**Q: What is the annual learning budget?**
> The annual learning budget is INR 25,000 per employee.
>
> Sources: `Employee_Handbook.pdf`

**Q: What are the payment terms with Kaveri Logistics?**
> The payment terms with Kaveri Logistics are 45 days from the invoice date.
>
> Sources: `Vendor_Agreement_Scanned.pdf`

**Q: When are supplier deliveries?**
> Supplier deliveries arrive every Tuesday and Friday.
>
> Sources: `Supplier_Email.txt`

**Q: What is the CEO's salary?**
> I couldn't find that in the documents.
>
> Sources: none

**Q: What is our stock option policy?**
> I couldn't find that in the documents.
>
> Sources: none

**Q: Is the refund window 365 days?**
> No, the refund window is 14 days.
>
> Sources: `Refund_Policy.pdf`

**Q: What was the refund window in the 2024 policy?**  
Filters: `{'folder': 'Archive', 'include_archived': True}`
> Customers may request a refund within 30 days of delivery.
>
> Sources: `Refund_Policy_2024.pdf`

**Q: What is the meal limit for G11 in a Tier 3 city?**
> The meal limit for G11 in a Tier 3 city is INR 2000.
>
> Sources: `Travel_Expense_Policy.pdf`

**Q: What is the capital of France?**
> I couldn't find that in the documents.
>
> Sources: none

## After editing, renaming and deleting files, then syncing again

Sync: 0 added, 1 updated, 1 renamed, 1 deleted, 5 skipped, 8 unchanged.

**Q: What is our refund policy?**
> Customers may request a refund within 10 days of delivery. Items must be unused and in original packaging. Perishable goods and gift cards are not refundable. Approved refunds are paid to the original payment method within 7 working days. Restocking fee: none.
>
> Sources: `Refund_Policy.pdf`

**Q: What should I do if I lose my laptop?**
> Report the lost laptop to the IT helpdesk within 2 hours. IT will lock the account and wipe the device remotely. File a police report within 24 hours for theft.
>
> Sources: `SOP-SEC-014.txt`

**Q: How many earned leaves does an intern get?**
> I couldn't find that in the documents.
>
> Sources: none

Result: 18 of 18 answers passed the automatic check.
