"""Timeline view over normalized parsed artifact records."""

from tkinter import ttk

from cybrot.case_store import list_artifacts


class Timeline:
    name = "Timeline"
    version = "1.0.0"
    description = "Review supported parsed events in time order with source references."

    def create_page(self, parent: ttk.Frame, context):
        ttk.Label(parent, text="Case timeline", font=("Segoe UI", 16, "bold")).pack(anchor="w")
        ttk.Label(parent, text="Events are shown with their source file and original database row locator.",
                  foreground="#64778c").pack(anchor="w", pady=(4, 12))
        filters = ttk.Frame(parent)
        filters.pack(fill="x", pady=(0, 8))
        ttk.Label(filters, text="Type:").pack(side="left")
        type_filter = ttk.Combobox(filters, state="readonly", width=20,
                                   values=("All types", "message", "call", "browser_visit", "contact"))
        type_filter.current(0)
        type_filter.pack(side="left", padx=8)
        tree = ttk.Treeview(parent, columns=("time", "type", "title", "evidence", "locator"), show="headings")
        for column, title, width in [("time", "Time (UTC)", 190), ("type", "Type", 120),
                                     ("title", "Event", 260), ("evidence", "Evidence file", 200),
                                     ("locator", "Source row", 180)]:
            tree.heading(column, text=title)
            tree.column(column, width=width, anchor="w")
        tree.pack(fill="both", expand=True)
        status = ttk.Label(parent, text="No case open", foreground="#64778c")
        status.pack(anchor="w", pady=(8, 0))

        def refresh():
            for row in tree.get_children():
                tree.delete(row)
            case_dir = context.case_directory()
            if not case_dir:
                status.configure(text="Open a case to review its timeline.")
                return
            kind = type_filter.get()
            records = [item for item in list_artifacts(case_dir)
                       if (kind == "All types" or item["artifact_type"] == kind) and item["event_time"]]
            records.sort(key=lambda item: item["event_time"])
            for item in records:
                tree.insert("", "end", values=(item["event_time"], item["artifact_type"], item["title"],
                    item["file_name"], item["source_locator"]))
            status.configure(text=f"{len(records)} time-stamped event(s) — chronological order")

        type_filter.bind("<<ComboboxSelected>>", lambda _event: refresh())
        self.refresh = refresh
        refresh()


def create_plugin():
    return Timeline()
