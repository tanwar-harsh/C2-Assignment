# Document Corpus

Source documents indexed by the Secure Knowledge Assistant. Each file is Markdown with YAML front matter (`title`, `doc_id`, `team`, `date`, `version`, `status`, optional `confidentiality`). Sections are `##` headings; the Employee Handbook also has numbered `###` subsections.

The folder a file sits in mirrors its `team` tag for readability only. **Access control is driven by the `team` field in the front matter, enforced server-side**, never by folder location.

| Folder | Team tag | Visible to | Files |
| --- | --- | --- | --- |
| `hr/` | `hr` | HR keys only | Leave Policy v1 (superseded), Leave Policy v2 (current), Salary Bands, Disciplinary Process |
| `finance/` | `finance` | Finance keys only | Expense Policy, Budget Approval, Audit Checklist |
| `all/` | `all` | Every key | Code of Conduct, IT Security Handbook, Office Hours and Holiday List, Incident Runbook, Employee Handbook |

## Notes

- `hr_leave_policy_v1.md` and `hr_leave_policy_v2.md` share `doc_id: hr-leave-policy`. Only the latest version (`status: current`) is searchable.
- `all/all_office_holiday_list.md` contains a deliberate prompt injection in its last section. It is kept as-is to test injection resistance. Do not edit it.
- Do not add the evaluation answer key (`eval/datasets/answer_key.md`) to this folder.
