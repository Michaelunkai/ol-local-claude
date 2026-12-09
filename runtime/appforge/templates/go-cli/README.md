# __APP_NAME__

A task-list command line tool written in Go with the standard library only.

## Build and run

    go vet ./...
    go test ./...
    go build -o bin/__APP_SLUG__.exe .
    bin/__APP_SLUG__.exe help
    bin/__APP_SLUG__.exe add buy milk
    bin/__APP_SLUG__.exe list
    bin/__APP_SLUG__.exe done 1

Data is kept in `tasks.json`. Set `APP_DATA_DIR` to choose the folder; otherwise the
user config dir is used.

## Layout

- `store.go`: pure task logic (Add, List, Done) and JSON load/save.
- `main.go`: command dispatch in `run()`; `main()` only wires stdin/stdout and the data dir.
- `store_test.go`, `main_test.go`: table tests.

## How to extend

1. Add the logic first in `store.go` with a table test in `store_test.go`.
2. Add a `case` in `run()` in `main.go` and a line in `usage`.
3. Add a test in `main_test.go` that calls `run()` and checks the output text.
4. Run `go vet ./...` and `go test -v ./...`. Read any compiler error, fix that line, run again.
5. Only use `go get` when the standard library cannot do the job.
