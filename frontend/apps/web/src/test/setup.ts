import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(cleanup);

// Flows take several requests; on a loaded machine the 1 s default times out spuriously.
configure({ asyncUtilTimeout: 3000 });
