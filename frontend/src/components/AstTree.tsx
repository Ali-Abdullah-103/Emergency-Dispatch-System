import { useState } from "react";
import type { AstNode } from "../api/schema";

interface AstNodeViewProps {
  node: AstNode;
  depth?: number;
}

function AstNodeView({ node, depth = 0 }: AstNodeViewProps) {
  const [open, setOpen] = useState(depth < 3);

  const rowClass =
    "flex items-center gap-1.5 rounded px-1.5 py-0.5 font-mono text-xs hover:bg-slate-100";

  if (node.type === "Literal") {
    return (
      <div className={rowClass}>
        <span className="text-slate-400">Literal</span>
        <span className="text-emerald-700">{JSON.stringify(node.value)}</span>
      </div>
    );
  }

  if (node.type === "Field") {
    return (
      <div className={rowClass}>
        <span className="text-slate-400">Field</span>
        <span className="text-slate-800">{node.path.join(".")}</span>
        <span className="text-[10px] text-slate-400">line {node.line}</span>
      </div>
    );
  }

  if (node.type === "ResourceRequest") {
    return (
      <div className={rowClass}>
        <span className="text-slate-400">Request</span>
        <span className="text-amber-700">{node.count}</span>
        <span className="text-slate-800">{node.kind}</span>
        {node.capability ? (
          <span className="text-emerald-700">[{node.capability}]</span>
        ) : null}
      </div>
    );
  }

  if (node.type === "Route") {
    return (
      <div className={rowClass}>
        <span className="text-slate-400">Route</span>
        <span className="text-slate-800">
          {node.unit ?? "general (any unit)"}
        </span>
      </div>
    );
  }

  if (node.type === "Program") {
    return (
      <div>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className={`${rowClass} w-full text-left font-semibold text-brand-700`}
        >
          <span>{open ? "▾" : "▸"}</span>
          <span>Program</span>
          <span className="text-[10px] font-normal text-slate-400">
            ({node.rules.length} rules)
          </span>
        </button>
        {open ? (
          <div className="ml-4 border-l border-slate-200 pl-2">
            {node.rules.map((rule, idx) => (
              <AstNodeView key={idx} node={rule} depth={depth + 1} />
            ))}
          </div>
        ) : null}
      </div>
    );
  }

  if (node.type === "Rule") {
    return (
      <div>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className={`${rowClass} w-full text-left font-semibold text-slate-900`}
        >
          <span>{open ? "▾" : "▸"}</span>
          <span>Rule</span>
          <span className="text-brand-700">{node.name}</span>
          <span className="text-[10px] font-normal text-slate-500">
            priority={node.priority}
          </span>
          <span className="text-[10px] font-normal text-slate-400">
            line {node.line}
          </span>
        </button>
        {open ? (
          <div className="ml-4 space-y-0.5 border-l border-slate-200 pl-2">
            <div className="text-[11px] text-slate-500">condition:</div>
            <div className="ml-2">
              <AstNodeView node={node.condition} depth={depth + 1} />
            </div>
            {node.dispatch ? (
              <AstNodeView node={node.dispatch} depth={depth + 1} />
            ) : null}
            {node.within_km !== null ? (
              <div className={rowClass}>
                <span className="text-slate-400">within_km</span>
                <span className="text-amber-700">{node.within_km}</span>
              </div>
            ) : null}
            {node.route ? (
              <AstNodeView node={node.route} depth={depth + 1} />
            ) : null}
            {node.fallback_km !== null ? (
              <div className={rowClass}>
                <span className="text-slate-400">fallback_km</span>
                <span className="text-amber-700">{node.fallback_km}</span>
              </div>
            ) : null}
            {node.notify.map((target, idx) => (
              <div key={idx} className={rowClass}>
                <span className="text-slate-400">notify</span>
                <span className="text-emerald-700">{target}</span>
              </div>
            ))}
          </div>
        ) : null}
      </div>
    );
  }

  if (node.type === "Dispatch") {
    return (
      <div>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className={`${rowClass} w-full text-left text-slate-700`}
        >
          <span>{open ? "▾" : "▸"}</span>
          <span>Dispatch</span>
        </button>
        {open ? (
          <div className="ml-4 border-l border-slate-200 pl-2">
            {node.requests.map((req, idx) => (
              <AstNodeView key={idx} node={req} depth={depth + 1} />
            ))}
          </div>
        ) : null}
      </div>
    );
  }

  if (node.type === "And" || node.type === "Or") {
    return (
      <div>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className={`${rowClass} w-full text-left font-medium text-brand-700`}
        >
          <span>{open ? "▾" : "▸"}</span>
          <span>{node.type}</span>
        </button>
        {open ? (
          <div className="ml-4 border-l border-slate-200 pl-2">
            <AstNodeView node={node.left} depth={depth + 1} />
            <AstNodeView node={node.right} depth={depth + 1} />
          </div>
        ) : null}
      </div>
    );
  }

  if (node.type === "Not") {
    return (
      <div>
        <div className={`${rowClass} font-medium text-rose-700`}>Not</div>
        <div className="ml-4 border-l border-slate-200 pl-2">
          <AstNodeView node={node.operand} depth={depth + 1} />
        </div>
      </div>
    );
  }

  if (node.type === "Compare") {
    return (
      <div>
        <div className={rowClass}>
          <span className="font-medium text-slate-700">Compare</span>
          <span className="text-rose-700">{node.op}</span>
        </div>
        <div className="ml-4 border-l border-slate-200 pl-2">
          <AstNodeView node={node.left} depth={depth + 1} />
          <AstNodeView node={node.right} depth={depth + 1} />
        </div>
      </div>
    );
  }

  if (node.type === "Matches") {
    return (
      <div>
        <div className={rowClass}>
          <span className="font-medium text-slate-700">Matches</span>
          <span className="text-emerald-700">/{node.pattern}/i</span>
        </div>
        <div className="ml-4 border-l border-slate-200 pl-2">
          <AstNodeView node={node.target} depth={depth + 1} />
        </div>
      </div>
    );
  }

  return null;
}

interface AstTreeProps {
  node: AstNode | null;
}

export function AstTree({ node }: AstTreeProps) {
  if (node === null) {
    return (
      <div className="rounded border border-dashed border-slate-300 bg-slate-50 px-4 py-6 text-center text-xs text-slate-500">
        No AST available. Fix syntax errors and validate again.
      </div>
    );
  }

  return (
    <div
      data-testid="ast-tree"
      className="max-h-[420px] overflow-auto rounded border border-slate-200 bg-slate-50/70 p-3"
    >
      <AstNodeView node={node} />
    </div>
  );
}
