# Results on a real Google Drive folder

The sample files in a Google Drive folder, read with an API key through the running API. Both `.docx` files were
converted to Google Docs, and `Empty_Notes.txt` was not uploaded.

First sync: 11 added, 4 skipped (image, restricted, password protected, corrupt), 56 chunks, 14.9 s.

The first sync was repeated from scratch with OAuth instead of the API key: the same 11 added, 4 skipped and 56 chunks, 12.4 s.

| Change made in Drive | Next sync | Answer to "What is the monthly parking fee?" |
|---|---|---|
| Added a Google Doc | 1 added, 11 unchanged | INR 700 |
| Edited the fee | 1 updated, 11 unchanged | INR 950 |
| Renamed it | 1 renamed, 11 unchanged | INR 950, source shows the new name |
| Deleted it | 1 deleted, 11 unchanged | I couldn't find that in the documents. |

## Questions

**Q: What is our refund policy?**
> Customers may request a refund within 14 days of delivery. Items must be unused and in original packaging. Perishable goods and gift cards are not refundable. Approved refunds are paid to the original payment method within 7 working days. There is no restocking fee.
>
> Sources: `Refund_Policy.pdf`

**Q: What are our company policies on compliance?**
> Employees must declare any gift worth more than INR 2,000 within 5 working days. Customer invoices are retained for 8 years. CCTV footage is retained for 30 days. Report suspected violations to the Compliance Officer or the anonymous ethics mailbox. Retaliation is prohibited. All staff complete compliance training every year by 30 June.
>
> Sources: `Compliance_Policy`

**Q: How many earned leaves does an intern get?**
> An intern gets 6 earned leaves.
>
> Sources: `Leave_Policy`

**Q: What is the hotel limit for grade G7 in a Tier 2 city?**
> The hotel limit for grade G7 in a Tier 2 city is INR 6400.
>
> Sources: `Travel_Expense_Policy.pdf`

**Q: What should I do if I lose my laptop?**
> Report the lost laptop to the IT helpdesk within 2 hours. IT will lock the account and wipe the device remotely. File a police report within 24 hours for theft. Incident severity 1 is escalated to the CISO immediately.
>
> Sources: `IT_Security_SOP.txt`

**Q: What does SOP-SEC-014 cover?**
> SOP-SEC-014 covers laptop loss and security incidents. It includes reporting a lost or stolen laptop to the IT helpdesk within 2 hours, IT locking the account and wiping the device remotely, password requirements of at least 14 characters with MFA, filing a police report within 24 hours for theft, and escalating incident severity 1 to the CISO immediately.
>
> Sources: `IT_Security_SOP.txt`

**Q: What is the annual learning budget?**
> The annual learning budget is INR 25,000 per employee, unused amounts lapse on 31 March.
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
Filters: `folder=Archive`, `include_archived=true`
> Customers may request a refund within 30 days of delivery.
>
> Sources: `Refund_Policy_2024.pdf`

**Q: What is the meal limit for G11 in a Tier 3 city?**
> The meal limit for G11 in a Tier 3 city is 2000 INR.
>
> Sources: `Travel_Expense_Policy.pdf`

**Q: What is the capital of France?**
> I couldn't find that in the documents.
>
> Sources: none
