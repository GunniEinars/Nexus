// D144: testing-library's `findBy…`/`waitFor` default of 1 s starved under host load (2026-12-08: App.test "sends an
// owner message…" could not find "Needs attention" while pytest ran alongside). Gates now run serially (host heavy
// lane); 5 s is headroom, not a fix for concurrency.
import { configure } from "@testing-library/react";

configure({ asyncUtilTimeout: 5000 });
