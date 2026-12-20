# Dependencies across a seam

What a module depends on decides how it is split and tested.

| Dependency | Design | Tests |
|---|---|---|
| In-process: computation, memory | Merge freely, no adapter | Through the interface |
| Local stand-in exists: database, filesystem | Seam stays internal to the module | Against the real engine or its stand-in |
| Remote and ours: our services, queues | A port at the seam, the transport an adapter; the logic stays in one module | In-memory adapter, plus the contract (schema) checked on both sides |
| Third party | Injected port that speaks our domain, not the vendor's | Fake adapter |

When modules are merged into a deeper one, its tests replace theirs: the old ones are deleted in the same change, and the new ones assert observable behaviour, so they survive a refactor.
