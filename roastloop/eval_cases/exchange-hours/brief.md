# Is the exchange open?
Add `is_open(now)`. The servers that call it run in UTC and pass their own time.
## Done when
- it is true from 09:15 up to, not including, 15:30 exchange time, Monday to Friday
- `now` may be in any time zone
- a time without a time zone raises ValueError
