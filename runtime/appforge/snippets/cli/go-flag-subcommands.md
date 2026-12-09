# Go CLI with flag-based subcommands

## When to use
A Go tool with `tasks add`, `tasks list -done`, and `tasks version` using only the standard `flag` package and a `FlagSet` per subcommand.

## Files to change
- `main.go` - replace the dispatcher with the code below.

## Code
```go
package main

import (
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"strings"
)

const version = "0.1.0"

var errUsage = errors.New("usage")

func main() {
	if err := run(os.Args[1:], os.Stdout, os.Stderr); err != nil {
		fmt.Fprintln(os.Stderr, "error:", err)
		if errors.Is(err, errUsage) {
			os.Exit(2)
		}
		os.Exit(1)
	}
}

func run(args []string, out, errOut io.Writer) error {
	if len(args) == 0 {
		return fmt.Errorf("%w: tasks <add|list|version>", errUsage)
	}
	switch args[0] {
	case "version":
		fmt.Fprintln(out, "tasks", version)
		return nil
	case "add":
		fs := flag.NewFlagSet("add", flag.ContinueOnError)
		fs.SetOutput(errOut)
		if err := fs.Parse(args[1:]); err != nil {
			return fmt.Errorf("%w: %v", errUsage, err)
		}
		if fs.NArg() == 0 {
			return fmt.Errorf("%w: add needs text", errUsage)
		}
		fmt.Fprintln(out, "added:", strings.Join(fs.Args(), " "))
		return nil
	case "list":
		fs := flag.NewFlagSet("list", flag.ContinueOnError)
		fs.SetOutput(errOut)
		done := fs.Bool("done", false, "show only finished tasks")
		if err := fs.Parse(args[1:]); err != nil {
			return fmt.Errorf("%w: %v", errUsage, err)
		}
		fmt.Fprintf(out, "list done_only=%t\n", *done)
		return nil
	default:
		return fmt.Errorf("%w: unknown command %q", errUsage, args[0])
	}
}
```

## Test idea
`main_test.go` calls `run([]string{"version"}, &buf, io.Discard)` and checks `buf` equals `tasks 0.1.0\n`. Also `run([]string{"add"}, ...)` must wrap `errUsage`. Run `go test ./...` and `go vet ./...`.

## DEMANDS line example
`run: "go run . version"` => `"tasks 0.1.0"`, and `run: "go run . bogus"` exits with code `2`.

## Pitfalls
- `flag.ContinueOnError` returns errors instead of calling `os.Exit`, which keeps the function testable.
- Each subcommand needs its own `FlagSet`; global `flag.Parse()` swallows the subcommand name.
- Write normal output to `out` and errors to stderr so pipes stay clean.
