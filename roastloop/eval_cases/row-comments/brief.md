# Skip comments when reading rows
Lines that start with `#` are comments.
## Done when
- `read_rows` leaves out comment lines, also when they are indented
- a `#` later in a line is kept
