import { useEffect, useState, type FormEvent } from "react";
import {
  loadWatchedTopics,
  showToast,
  stripAccents,
  subscribeWatchedTopics,
  toggleWatchedTopic,
} from "../../lib/assistantStorage";
import { safeUrl } from "../../lib/format";

interface NovedadItem {
  tipo?: string;
  titulo?: string;
  fecha?: string;
  url?: string;
}

interface WatchedTemaInfo {
  tema: string;
  total?: number;
  novedades?: NovedadItem[];
}

function TopicDetail({
  topic,
  info,
  onAsk,
}: {
  topic: string;
  info: WatchedTemaInfo | undefined;
  onAsk: (question: string) => void;
}) {
  const items = info?.novedades ?? [];
  return (
    <div className="watched-topic-detail">
      <div className="watched-detail-head">
        <strong>Novedades sobre &quot;{topic}&quot;</strong>
        <button
          type="button"
          className="btn-text-accent"
          onClick={() => onAsk(`¿Qué novedades oficiales recientes hay sobre ${topic}?`)}
        >
          Consultar novedades →
        </button>
      </div>
      {items.length > 0 ? (
        <div className="watched-items">
          {items.map((item, idx) => (
            <a
              key={`${item.url ?? item.titulo ?? idx}-${idx}`}
              className="watched-item-row"
              href={safeUrl(item.url)}
              target="_blank"
              rel="noopener noreferrer"
            >
              <span className="watched-item-tag">{item.tipo || "Oficial"}</span>
              <span className="watched-item-title">{item.titulo || ""}</span>
              {item.fecha ? <span className="watched-item-date">{item.fecha}</span> : null}
            </a>
          ))}
        </div>
      ) : (
        <p className="surface-muted" style={{ margin: 0, fontSize: 13 }}>
          Sin novedades recientes registradas todavía.
        </p>
      )}
    </div>
  );
}

export function WatchedTopicsBox({ onAsk }: { onAsk: (question: string) => void }) {
  const [topics, setTopics] = useState<string[]>(loadWatchedTopics);
  const [addingOpen, setAddingOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [activeTopic, setActiveTopic] = useState<string | null>(null);
  const [byTopic, setByTopic] = useState<Map<string, WatchedTemaInfo>>(new Map());

  useEffect(() => {
    return subscribeWatchedTopics(() => {
      setTopics(loadWatchedTopics());
    });
  }, []);

  useEffect(() => {
    if (topics.length === 0) {
      return;
    }
    let active = true;
    fetch("/api/temas/novedades", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ topics }),
    })
      .then((res) => (res.ok ? (res.json() as Promise<{ temas?: WatchedTemaInfo[] }>) : null))
      .then((data) => {
        if (!active || !data?.temas) {
          return;
        }
        const map = new Map<string, WatchedTemaInfo>();
        for (const item of data.temas) {
          map.set(stripAccents(item.tema), item);
        }
        setByTopic(map);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [topics]);

  function handleSave(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    const res = toggleWatchedTopic(draft);
    if (res.limitReached) {
      showToast("Podés seguir hasta 6 temas a la vez");
      return;
    }
    if (res.added) {
      showToast(`Siguiendo: ${draft.trim()}`);
    }
    setDraft("");
    setAddingOpen(false);
  }

  function handleRemove(topic: string): void {
    toggleWatchedTopic(topic);
    if (activeTopic && stripAccents(activeTopic) === stripAccents(topic)) {
      setActiveTopic(null);
    }
    showToast("Dejaste de seguir este tema");
  }

  const activeInfo = activeTopic ? byTopic.get(stripAccents(activeTopic)) : undefined;

  return (
    <section
      className="watched-topics-box"
      id="watched-topics-box"
      aria-label="Temas que seguís"
      hidden={topics.length === 0 && !addingOpen}
    >
      <div className="watched-topics-head">
        <span className="watched-topics-title">Temas que seguís</span>
        <button
          type="button"
          className="watched-add-btn"
          onClick={() => setAddingOpen((prev) => !prev)}
        >
          + Agregar
        </button>
      </div>
      {addingOpen ? (
        <form className="watched-add-row" onSubmit={handleSave}>
          <input
            type="text"
            className="input-modern watched-add-input"
            maxLength={80}
            placeholder="Ej: OSE, alquileres, salarios…"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
          />
          <button type="submit" className="btn-primary-modern watched-save-btn">
            Seguir
          </button>
        </form>
      ) : null}
      <div className="watched-topics-list">
        {topics.map((topic) => {
          const info = byTopic.get(stripAccents(topic));
          const count = info ? Number(info.total ?? 0) : 0;
          const isActive =
            activeTopic !== null && stripAccents(activeTopic) === stripAccents(topic);
          return (
            <div key={topic} className={`watched-topic-pill${isActive ? " is-active" : ""}`}>
              <button
                type="button"
                className="watched-pill-main"
                onClick={() => setActiveTopic(isActive ? null : topic)}
              >
                <span>{topic}</span>
                {count > 0 ? <span className="watched-count">{count}</span> : null}
              </button>
              <button
                type="button"
                className="watched-pill-rm"
                aria-label={`Dejar de seguir ${topic}`}
                title="Dejar de seguir"
                onClick={() => handleRemove(topic)}
              >
                ×
              </button>
            </div>
          );
        })}
      </div>
      {activeTopic ? <TopicDetail topic={activeTopic} info={activeInfo} onAsk={onAsk} /> : null}
    </section>
  );
}
