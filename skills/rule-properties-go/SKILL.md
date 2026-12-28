---
name: rule-properties-go
description: "Go rule property syntax and example using testing/quick or rapid with go test. Use together with rule-properties in Go repositories."
---

# Rule properties: Go (testing/quick or rapid)

- Tag comment above the test function: "// BR-12 property"
- Use the property library configured by the repo (rapid or standard library testing/quick).
- Do not hardcode a fixed seed or iteration count inside the test.

```go
// BR-2 property
func TestDiscountNeverMakesPriceNegative(t *testing.T) {
    f := func(price, coupon uint32, pct uint8) bool {
        return ApplyDiscount(int(price), int(pct%101), int(coupon)) >= 0
    }
    if err := quick.Check(f, nil); err != nil {
        t.Fatal(err)
    }
}
```
