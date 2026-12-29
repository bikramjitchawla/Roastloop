# Make quantity() fast
`quantity` counts up one by one. Work it out directly instead. Amounts are whole numbers, and the price is above 0.
## Done when
- there is no loop any more
- the results stay the same
