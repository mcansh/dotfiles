---
description: Node.js built-in module imports
alwaysApply: true
---

# Node.js built-in imports

Import a Node.js built-in module with a namespace import and the `node:` protocol.

```ts
import * as fs from "node:fs";
import * as fsp from "node:fs/promises";
import * as assert from "node:assert/strict";
import * as path from "node:path";
import * as cp from "node:child_process";
```

Use this form for every built-in, including `node:fs/promises` and `node:url`. A default import (`import fs from "node:fs"`) or a named import (`import { readFile } from "node:fs"`) is the wrong form.
