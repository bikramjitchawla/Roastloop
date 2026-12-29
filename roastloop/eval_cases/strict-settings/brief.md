# Refuse wrong settings
A typo in the settings goes unnoticed today.
## Done when
- a line without `=` or without a name raises ValueError
- a name that is set twice raises ValueError
- the message has the line number
