## 1. Request

“I want a list of what we agreed to do after each meeting, with an owner and a due date. Our team has its own habits for deciding who owns a task and when it is due.”
A generic task list kept ideas. A calendar parser could find dates but could not tell which tasks we accepted.
These notes are invented. Use real material for your own skill.

## 2. What counts as correct

Judge each answer using the meeting notes and the rules in this section.

List commitments to do work after the meeting. A promise counts even if made in passing. Leave out requests, tentative offers, and ideas that no one accepted. Leave out completed work and work the group later cancels.

Use the line that first introduces the task, even if the group agrees to it later. Use the final owner after an accepted handover. Our team rule is that if the group agrees to a task and nobody takes it, the person who first raised it owns it.

Use the meeting date on line 1. A bare weekday means the first such day strictly after the meeting date, so the same weekday means seven days later. Tomorrow means the next calendar day. End of next week means Friday of the Monday-through-Sunday week after the meeting week. Use the last agreed deadline. Our team rule is that an agreed task without a deadline is due seven calendar days after the meeting date. Write dates as `YYYY-MM-DD`.

Return only a JSON array in ascending line order. Each entry has exactly `line` (an integer), `owner` (a person's name), and `due` (a date string). Use `[]` when there are no tasks.

## 3. Measures

Count correct cases, false passes, and open defects. The goal is 8 of 8 cases with zero false passes. When measuring speed or tokens, record seconds and token counts with their source.

## 4. Test set

`meeting-todos@v1` contains eight invented meeting notes and three planted wrong answers. Each trap uses the same notes and expected answer as a hard case.

For your own skill, choose real items by file name or date before opening them. Reserve one for step 2 and one for the last run, plus a spare if possible. Keep the last-run items unseen until used.

## 5. When to stop

Stop with zero open defects when the goal of 8 of 8 with zero false passes is met or another stop condition applies. If the budget runs out with defects open, list them in `STOP.md` and stop as `not tempered`.

## 6. Do not touch

Keep the output fields and their types. Keep the sealed notes and answers fixed during a loop.

## 7. Open questions

None open.
