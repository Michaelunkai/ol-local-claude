# __APP_NAME__

A REST API backend with a small web UI. Node.js `node:http` only (zero dependencies).
Items are stored in a JSON file (default `~/.__APP_SLUG__/items.json`, override with env `DATA_FILE`).

## Usage

    node src/server.mjs            # http://127.0.0.1:3000 (PORT env changes the port)
    npm test                       # node --test, starts the server on a random port

## Endpoints

| Method | Path             | Success | Errors                                  |
|--------|------------------|---------|-----------------------------------------|
| GET    | /health          | 200     | 405                                     |
| GET    | /                | 200 UI  | 405                                     |
| GET    | /api/items       | 200     | 405                                     |
| POST   | /api/items       | 201     | 400 bad JSON, 422 missing title, 413    |
| DELETE | /api/items/:id   | 204     | 404 unknown id, 405                     |

Example: `curl -X POST -H "Content-Type: application/json" -d "{\"title\":\"Milk\"}" http://127.0.0.1:3000/api/items`

## Layout

- `src/server.mjs` - routes, validation, JSON storage, `createServer()` and `start(port, dataFile)`.
- `public/index.html` - the UI (calls the API with fetch).
- `test/api.test.mjs` - node:test tests that start the server on port 0.

## How to extend

1. Add the storage logic as a function in `src/server.mjs` (take the data file, return the result).
2. Add a route branch in `route()` (check `req.method` and the path; wrong method -> 405).
3. Validate input and throw `httpError(422, 'clear message with an example')` on bad data.
4. Add one test per endpoint in `test/api.test.mjs` (success status + one error status). Run `npm test`
   and expect `# fail 0`.
5. Add a line to the endpoint table above and to the UI if the user sees it.
