# HTML tool: notes for the agent

Delete this file from the new tool's folder once you have read it.

The style is simonw/tools: a whole tool in one `index.html`.

- Inline CSS and JavaScript, no build step, no framework. Plain DOM code is
  enough for nearly every tool.
- A library is fine when it saves real work (parsing a file format, charts, SQL
  in the browser): load it from a CDN with a pinned version, e.g.
  `import Papa from "https://cdn.jsdelivr.net/npm/papaparse@5.4.1/+esm"`.
- Input by paste, file picker or drop; output by copy button or download link
  (`URL.createObjectURL(new Blob([...]))`). Keep state in the URL hash or
  `localStorage` when reloading should not lose work.
- Works offline once loaded and sends nothing anywhere unless the tool is about
  calling an API.
- Readable on a phone: the template's CSS already handles width and dark mode.
- Check it by serving the folder (`python3 -m http.server -d <tool-name>`) and
  opening it in a browser, not only by reading the code.
