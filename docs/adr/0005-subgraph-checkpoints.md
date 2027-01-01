# ADR 0005: Child graphs checkpoint on the parent thread

## Status

Accepted

## Context

The research pipeline invokes intake, role fit, and outreach with `ainvoke` from parent nodes. Those child graphs were compiled without the parent checkpointer, and the parent node did not pass its runnable config. A worker restart then called the graph again with the original run input. LangGraph treats a new input on an existing thread as a new invocation, so a finished child node could run again.

LangGraph 1.3 can inherit a parent checkpointer when a child is invoked from a parent node. That inheritance was implicit. The worker still replayed the original input after a crash, which restarted finished nodes.

## Decision

- Compile each pipeline child with the same checkpointer the parent graph received.
- Pass the parent node's runnable config into the child `ainvoke`, so the child checkpoint namespace stays under the parent thread.
- `guarded_node` forwards that config to nodes that declare a `config` parameter.
- On worker entry, if the thread already has checkpoint state and there is no approval resume payload, continue with no new input. A fresh thread still starts from the run input. An approval resume still uses `Command(resume=...)`.

## Alternatives considered

- **Register each compiled child with `add_node`.** That is a nested subgraph, but the parent and child states differ, so the parent would still need an adapter node.
- **Keep implicit checkpointer inheritance and only stop replaying input.** Resume would depend on LangGraph's default inheritance, which a later compile flag could turn off without a failing test of the wiring.
- **Compile children with `checkpointer=False`.** That opts out of child checkpoints and cannot resume inside a child.

## Tradeoffs

- The children are still invoked with `ainvoke`. They are not compiled into the parent with `add_node`.
- Resuming an interrupt re-executes the interrupted node. Nodes that already finished are not run again.
- A crash inside a child is resumable only when the checkpointer is durable. The in-memory saver used by tests does not survive a process exit.
