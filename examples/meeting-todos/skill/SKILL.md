---
name: meeting-todos
description: Pick out to-dos from short meeting notes.
---

# Meeting to-dos

Read the meeting notes and list the tasks agreed on for after the meeting.

Write only a JSON array, sorted by line. Use one object per task.

```json
[
  {"line": 12, "owner": "Name", "due": "2027-02-04"}
]
```

- `line` is the line number in the notes, starting at 1.
- `owner` is the person's name.
- `due` is the due date as `YYYY-MM-DD`.
- Use `[]` if there are no tasks.
