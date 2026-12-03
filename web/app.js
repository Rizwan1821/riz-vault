import {
  $,
  el,
  api,
  form,
  field,
  input,
  area,
  select,
  encode,
  button,
  section,
  empty,
  notify,
  attempt,
  download,
} from "./client.js";
let query = "", current = null;
let documentRequest = 0;
const sourceLines = (content) => content.split(/\r\n|[\n\r\v\f\u001c-\u001e\u0085\u2028\u2029]/);

async function view(id) {
  const request = ++documentRequest;
  const panel = $("detail");
  const d = await api("detail", { id });
  if (request !== documentRequest || !panel?.isConnected) return;
  current = id;
  const run = (op, body = {}) => api(op, { id, ...body });
  const cites = el("div", {});
  const share = el("div", {});
  const lines = d.content ? sourceLines(d.content) : [];
  if (lines.at(-1) === "") lines.pop();
  const pageSize = 100;
  let startLine = 0;
  const source = el("ol", { class: "source", "aria-label": "Numbered source text" });
  const position = el("span", { role: "status" });
  const previous = button("Previous source lines", () => showSource(startLine - pageSize));
  const next = button("Next source lines", () => showSource(startLine + pageSize));
  function showSource(offset) {
    startLine = offset;
    const endLine = Math.min(offset + pageSize, lines.length);
    source.replaceChildren(...lines.slice(offset, endLine).map((line, index) => {
      const number = offset + index + 1;
      return el("li", {},
        el("div", { id: "source-line-" + number, tabindex: "-1" },
          el("span", { class: "line-number" }, String(number)),
          el("span", {}, line)));
    }));
    source.scrollTop = 0;
    position.textContent = "Lines " + (offset + 1) + "–" + endLine + " of " + lines.length;
    previous.hidden = offset === 0;
    next.hidden = endLine === lines.length;
  }
  if (lines.length) showSource(0);
  panel.replaceChildren(
    section(
      d.name,
      el("span", { class: "tag" }, d.category),
      el("p", { class: "muted" }, d.method),
      lines.length ? source : empty("No transcript available."),
      lines.length > pageSize ? el("div", { class: "source-controls" }, previous, position, next) : null,
      form(
        "Find source lines",
        [
          field(
            "Question about this document",
            input("question", "search", { required: true }),
          ),
        ],
        async (b) => {
          const result = await run("ask", b);
          cites.replaceChildren(
            ...(result.lines.length
              ? result.lines.map((x) =>
                  el("p", {}, button("Go to line " + x.line, () => {
                    const offset = Math.floor((x.line - 1) / pageSize) * pageSize;
                    if (offset !== startLine) showSource(offset);
                    const line = source.querySelector("#source-line-" + x.line);
                    if (line) {
                      line.focus({ preventScroll: true });
                      line.scrollIntoView({ block: "center" });
                    }
                  }), " " + x.quote),
                )
              : [empty("No matching line in this document.")]),
          );
        },
      ),
      cites,
      el(
        "details",
        {},
        el("summary", {}, "Edit document information"),
        form(
          "Save changes",
          [
            field(
              "Document title",
              input("name", "text", { value: d.name, required: true }),
            ),
            field(
              "Category",
              select("category", [
                d.category,
                ...["Education", "Receipts", "Agreements", "Other"].filter(
                  (x) => x !== d.category,
                ),
              ]),
            ),
            field("Expiry date", input("expiry", "date", { value: d.expiry })),
          ],
          async (b) => {
            await run("edit", b);
            await refresh();
          },
        ),
      ),
      button("Download original", async () => {
        const x = await run("original");
        download(
          x.name,
          Uint8Array.from(atob(x.file), (c) => c.charCodeAt(0)),
          "application/octet-stream",
        );
      }),
      el(
        "details",
        {},
        el("summary", {}, "Share a redacted excerpt"),
        button("Review excerpt", async () => {
          const x = await run("preview");
          const box = area("excerpt", { required: true, maxlength: 10000 });
          box.value = x.text.slice(0, 10000);
          share.replaceChildren(
            form(
              "Create 15-minute code",
              [
                field(
                  "Remove any remaining private information by selecting a contiguous excerpt",
                  box,
                ),
              ],
              async (b) => {
                const r = await run("share", b);
                share.replaceChildren(
                  el(
                    "p",
                    {},
                    "Use this code in the local reader session before " +
                      r.expires,
                  ),
                  el("pre", {}, r.code),
                );
              },
            ),
          );
        }),
        share,
        button("Revoke this document’s codes", async () => {
          await run("revoke");
          share.replaceChildren();
          notify("Codes revoked.");
        }),
      ),
      el(
        "details",
        {},
        el("summary", {}, "Delete document"),
        form(
          "Delete document",
          [
            field(
              "Confirm by typing its full title",
              input("confirm", "text", { required: true }),
            ),
          ],
          async (b) => {
            await run("delete", b);
            current = null;
            await refresh();
          },
        ),
      ),
    ),
  );
}
async function refresh() {
  const request = ++documentRequest;
  const s = await api("state", { query });
  if (request !== documentRequest) return;
  $("role").textContent = s.role;
  if (s.role === "reader") {
    const result = el("div", {});
    $("app").replaceChildren(
      section(
        "Read a shared excerpt",
        form(
          "Open excerpt",
          [field("Share code", input("code", "password", { required: true }))],
          async (b) => {
            const x = await api("redeem", b);
            result.replaceChildren(el("pre", {}, x.excerpt));
          },
        ),
        result,
      ),
    );
    return;
  }
  const list = section(
    "My documents",
    form(
      "Search",
      [
        field(
          "Search content or try “expiring soon”",
          input("query", "search", { value: query }),
        ),
      ],
      async (b) => {
        query = b.query;
        current = null;
        await refresh();
      },
    ),
    s.docs.length
      ? s.docs.map((d) =>
          el(
            "div",
            { class: "row" },
            button(d.name, () => view(d.id)),
            el(
              "p",
              { class: "muted" },
              d.category,
              d.days === null
                ? ""
                : " · " + (d.days < 0 ? "Expired" : d.days + " days to expiry"),
            ),
          ),
        )
      : empty("No documents match."),
  );
  const uploader = el(
    "details",
    { class: "panel" },
    el("summary", {}, "Import a document"),
    form(
      "Encrypt and import",
      [
        field(
          "TXT, PDF or PNG · up to 5 MB",
          input("file", "file", { accept: ".txt,.pdf,.png", required: true }),
        ),
        field("Expiry date", input("expiry", "date")),
        field("Optional reviewed transcript", area("transcript")),
      ],
      async (b) => {
        const r = await api("import", {
          file: await encode(b.file),
          name: b.file.name,
          expiry: b.expiry,
          transcript: b.transcript,
        });
        current = r.id;
        query = "";
        await refresh();
        notify(
          r.duplicate
            ? "This file already exists."
            : "Document encrypted and saved.",
        );
      },
    ),
  );
  const detail = el("div", { id: "detail" });
  $("app").replaceChildren(
    el("div", { class: "library" },
      el("aside", { class: "library-index", "aria-label": "Document index" }, list, uploader),
      el("article", { class: "reading-room", "aria-label": "Document reader" }, detail)),
  );
  if (s.docs.length)
    await view(s.docs.some((d) => d.id === current) ? current : s.docs[0].id);
  else detail.replaceChildren(empty("Import a document to see its details."));
}
attempt(refresh);
