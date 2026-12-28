---
name: validation-properties-go
description: Go validation property examples using pgregory.net/rapid.
---

# Validation Properties for Go

Use `pgregory.net/rapid` (`go test`, factory 4.6) for input validation properties:

```go
// VAL age reject
func TestAgeRejectsInvalid(t *testing.T) {
    rapid.Check(t, func(t *rapid.T) {
        below := rapid.Bool().Draw(t, "below")
        d := int(rapid.Uint16().Draw(t, "distance"))
        a := -1 - d
        if !below { a = 131 + d }
        if IsValidAge(a) { t.Fatalf("accepted invalid age %d", a) }
    })
}

// VAL age accept
func TestAgeAcceptsValid(t *testing.T) {
    rapid.Check(t, func(t *rapid.T) {
        a := rapid.IntRange(0, 130).Draw(t, "age")
        if !IsValidAge(a) { t.Fatalf("rejected valid age %d", a) }
    })
}
```

A rule property in Go uses the same library. `factory-rules --properties` runs a Go property with
`-rapid.checks` and `-rapid.seed`, so do not set a seed or a number of checks in the test. To add
the library, the user runs `go get pgregory.net/rapid` (the factory prints it and never installs it).
