package main

import (
	"bytes"
	"strings"
	"testing"
)

func runCapture(t *testing.T, dir string, args ...string) (string, error) {
	t.Helper()
	var buf bytes.Buffer
	err := run(args, &buf, dir)
	return buf.String(), err
}

func TestHelpPrintsUsage(t *testing.T) {
	out, err := runCapture(t, t.TempDir())
	if err != nil {
		t.Fatalf("help returned error: %v", err)
	}
	if !strings.Contains(out, "Usage:") {
		t.Fatalf("help output missing Usage: %q", out)
	}
}

func TestAddListDoneFlow(t *testing.T) {
	dir := t.TempDir()
	out, err := runCapture(t, dir, "add", "buy", "milk")
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(out, "Added #1: buy milk") {
		t.Fatalf("unexpected add output: %q", out)
	}
	out, err = runCapture(t, dir, "list")
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(out, "[ ] #1 buy milk") {
		t.Fatalf("open list missing task: %q", out)
	}
	if _, err := runCapture(t, dir, "done", "1"); err != nil {
		t.Fatalf("done: %v", err)
	}
	out, _ = runCapture(t, dir, "list")
	if strings.Contains(out, "buy milk") {
		t.Fatalf("finished task still in open list: %q", out)
	}
	out, _ = runCapture(t, dir, "list", "-all")
	if !strings.Contains(out, "[x] #1 buy milk") {
		t.Fatalf("-all should show finished task: %q", out)
	}
}

func TestEmptyListMessage(t *testing.T) {
	out, err := runCapture(t, t.TempDir(), "list")
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(out, "No open tasks") {
		t.Fatalf("empty list message missing: %q", out)
	}
}

func TestBadInputReturnsError(t *testing.T) {
	dir := t.TempDir()
	cases := [][]string{
		{"add"},
		{"done"},
		{"done", "abc"},
		{"done", "99"},
		{"bogus"},
	}
	for _, args := range cases {
		if _, err := runCapture(t, dir, args...); err == nil {
			t.Errorf("args %v: expected an error", args)
		}
	}
}
