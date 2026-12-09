// __APP_NAME__: a small task-list command line tool.
package main

import (
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

const usage = `__APP_NAME__ - keep a list of tasks from the command line.

Usage:
  __APP_SLUG__ add <text...>    add an open task, e.g. add buy milk
  __APP_SLUG__ list [-all]      show open tasks (-all includes finished ones)
  __APP_SLUG__ done <id>        mark task <id> as finished
  __APP_SLUG__ help             show this help

Data file: tasks.json inside $APP_DATA_DIR, or the user config dir
(os.UserConfigDir()/__APP_SLUG__) when APP_DATA_DIR is not set.
`

// dataDir picks the folder that holds tasks.json.
func dataDir() (string, error) {
	if d := os.Getenv("APP_DATA_DIR"); d != "" {
		return d, nil
	}
	base, err := os.UserConfigDir()
	if err != nil {
		return "", err
	}
	return filepath.Join(base, "__APP_SLUG__"), nil
}

// run executes one command. It writes results to out and never calls os.Exit,
// so tests can drive it directly.
func run(args []string, out io.Writer, dir string) error {
	if len(args) == 0 || args[0] == "help" || args[0] == "-h" || args[0] == "--help" {
		fmt.Fprint(out, usage)
		return nil
	}
	path := filepath.Join(dir, "tasks.json")
	st, err := LoadStore(path)
	if err != nil {
		return err
	}
	switch args[0] {
	case "add":
		item, err := st.Add(strings.Join(args[1:], " "))
		if err != nil {
			return fmt.Errorf("add needs task text, e.g. add buy milk: %w", err)
		}
		if err := st.Save(path); err != nil {
			return err
		}
		fmt.Fprintf(out, "Added #%d: %s\n", item.ID, item.Text)
	case "list":
		fs := flag.NewFlagSet("list", flag.ContinueOnError)
		fs.SetOutput(io.Discard)
		all := fs.Bool("all", false, "include finished tasks")
		if err := fs.Parse(args[1:]); err != nil {
			return fmt.Errorf("list: %w (only -all is supported)", err)
		}
		items := st.List(*all)
		if len(items) == 0 {
			fmt.Fprintln(out, "No open tasks. Add one with: add <text>")
			return nil
		}
		for _, it := range items {
			fmt.Fprintln(out, FormatItem(it))
		}
	case "done":
		if len(args) < 2 {
			return errors.New("done needs a task id, e.g. done 1")
		}
		id, err := strconv.Atoi(args[1])
		if err != nil {
			return fmt.Errorf("bad id %q: must be a number", args[1])
		}
		if err := st.Done(id); err != nil {
			return err
		}
		if err := st.Save(path); err != nil {
			return err
		}
		fmt.Fprintf(out, "Done #%d\n", id)
	default:
		return fmt.Errorf("unknown command %q\n\n%s", args[0], usage)
	}
	return nil
}

func main() {
	dir, err := dataDir()
	if err != nil {
		fmt.Fprintln(os.Stderr, "error:", err)
		os.Exit(1)
	}
	if err := run(os.Args[1:], os.Stdout, dir); err != nil {
		fmt.Fprintln(os.Stderr, "error:", err)
		os.Exit(1)
	}
}
