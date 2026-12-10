import { defaultKeymap, history, historyKeymap, redo, undo } from "@codemirror/commands";
import { highlightSelectionMatches, openSearchPanel, search, searchKeymap } from "@codemirror/search";
import { Compartment, EditorState } from "@codemirror/state";
import {
  EditorView,
  type ViewUpdate,
  drawSelection,
  highlightSpecialChars,
  keymap,
  placeholder,
} from "@codemirror/view";
import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import { FRENCH_PHRASES } from "./phrases";
import { type SuggestionHandlers, suggestionKeymap, suggestionsExtension } from "./suggestions";

export interface EditorHandle {
  view: EditorView | null;
  undo(): void;
  redo(): void;
  search(): void;
  setText(text: string): void;
  focus(): void;
}

interface Props {
  initialText: string;
  spellcheck: boolean;
  fontSize: number;
  handlers: { current: SuggestionHandlers };
  onUpdate(u: ViewUpdate): void;
  label: string;
  describedBy?: string;
}

function nbspWidget(code: number): HTMLElement {
  const span = document.createElement("span");
  span.className = "cm-nbsp";
  span.textContent = code === 0x202f ? "·" : "°";
  span.title = code === 0x202f ? "Espace fine insécable" : "Espace insécable";
  return span;
}

export const Editor = forwardRef<EditorHandle, Props>(function Editor(props, ref) {
  const host = useRef<HTMLDivElement>(null);
  const viewRef = useRef<EditorView | null>(null);
  const attrs = useRef(new Compartment());
  const theme = useRef(new Compartment());
  const onUpdate = useRef(props.onUpdate);
  onUpdate.current = props.onUpdate;

  const contentAttrs = (spellcheck: boolean) =>
    EditorView.contentAttributes.of({
      spellcheck: spellcheck ? "true" : "false",
      autocorrect: "off",
      autocapitalize: "off",
      lang: "fr",
      "aria-label": props.label,
      ...(props.describedBy ? { "aria-describedby": props.describedBy } : {}),
    });
  const fontTheme = (size: number) => EditorView.theme({ ".cm-content": { fontSize: `${size}px` } });

  useEffect(() => {
    if (!host.current) return;
    const view = new EditorView({
      parent: host.current,
      state: EditorState.create({
        doc: props.initialText,
        extensions: [
          EditorState.phrases.of(FRENCH_PHRASES),
          history(),
          drawSelection(),
          EditorView.lineWrapping,
          highlightSpecialChars({ addSpecialChars: /[  ]/, render: nbspWidget }),
          highlightSelectionMatches(),
          search({ top: true }),
          placeholder("Saisissez ou collez votre texte ici…"),
          keymap.of([...suggestionKeymap(props.handlers), ...defaultKeymap, ...historyKeymap, ...searchKeymap]),
          suggestionsExtension(props.handlers),
          attrs.current.of(contentAttrs(props.spellcheck)),
          theme.current.of(fontTheme(props.fontSize)),
          EditorView.updateListener.of((u) => onUpdate.current(u)),
        ],
      }),
    });
    viewRef.current = view;
    return () => {
      view.destroy();
      viewRef.current = null;
    };
    // L'éditeur est créé une seule fois ; les options évoluent par compartiments.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    viewRef.current?.dispatch({ effects: attrs.current.reconfigure(contentAttrs(props.spellcheck)) });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [props.spellcheck]);

  useEffect(() => {
    viewRef.current?.dispatch({ effects: theme.current.reconfigure(fontTheme(props.fontSize)) });
  }, [props.fontSize]);

  useImperativeHandle(ref, () => ({
    get view() {
      return viewRef.current;
    },
    undo: () => {
      if (viewRef.current) undo(viewRef.current);
    },
    redo: () => {
      if (viewRef.current) redo(viewRef.current);
    },
    search: () => {
      if (viewRef.current) openSearchPanel(viewRef.current);
    },
    setText: (text: string) => {
      const v = viewRef.current;
      if (v) v.dispatch({ changes: { from: 0, to: v.state.doc.length, insert: text } });
    },
    focus: () => viewRef.current?.focus(),
  }));

  return <div ref={host} className="editor-host" />;
});
