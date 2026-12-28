---
name: rule-properties-python
description: "Python rule property syntax and example using Hypothesis and pytest. Use together with rule-properties in Python repositories."
---

# Rule properties: Python (Hypothesis + pytest)

- Tag comment above the test function: "# BR-12 property"
- The runner sets the seed, the case count, and disables the Hypothesis database.

```python
from hypothesis import given, strategies as st
# BR-2 property
@given(price=st.integers(0, 10**7), percent=st.integers(0, 100), coupon=st.integers(0, 10**7))
def test_discount_never_makes_price_negative(price, percent, coupon):
    assert apply_discount(price, percent, coupon) >= 0
```
