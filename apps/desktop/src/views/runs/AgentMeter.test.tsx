import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { UsageGroup } from "../../api/bridge";
import { AGENT_METER_NO_COST, AGENT_METER_NO_USAGE, AgentMeter, formatTokenCount } from "./AgentMeter";

function group(over: Partial<UsageGroup> = {}): UsageGroup {
  return {
    steps: 12,
    input_tokens: 12_300,
    output_tokens: 4_500,
    reasoning_tokens: 1_200,
    cache_read_tokens: 3_400,
    cache_write_tokens: 900,
    tokens_label: "measured",
    cost: 0.03,
    cost_label: "estimated (Kilo price table)",
    ...over,
  };
}

afterEach(cleanup);

describe("formatTokenCount", () => {
  it("shows thousands with one decimal and plain numbers below a thousand", () => {
    expect(formatTokenCount(0)).toBe("0");
    expect(formatTokenCount(999)).toBe("999");
    expect(formatTokenCount(1000)).toBe("1.0k");
    expect(formatTokenCount(12_300)).toBe("12.3k");
    expect(formatTokenCount(123_456)).toBe("123.5k");
  });
});

describe("AgentMeter", () => {
  it("shows steps, formatted tokens and cache reads", () => {
    render(<AgentMeter group={group()} />);
    expect(screen.getByText("12")).toBeTruthy();
    expect(screen.getByText("12.3k")).toBeTruthy();
    expect(screen.getByText("4.5k")).toBeTruthy();
    expect(screen.getByText("1.2k")).toBeTruthy();
    expect(screen.getByText("3.4k")).toBeTruthy();
  });

  it("passes the server's cost label through unchanged", () => {
    render(<AgentMeter group={group({ cost: 0.03, cost_label: "estimated (Kilo price table)" })} />);
    expect(screen.getByText("$0.03 estimated (Kilo price table)")).toBeTruthy();
  });

  it("says the cost was not measured when cost is null", () => {
    render(<AgentMeter group={group({ cost: null, cost_label: "estimated (Kilo price table)" })} />);
    expect(screen.getByText(AGENT_METER_NO_COST)).toBeTruthy();
    expect(screen.queryByText(/Kilo price table/)).toBeNull();
  });

  it("shows the no-usage text for a null group", () => {
    render(<AgentMeter group={null} />);
    expect(screen.getByText(AGENT_METER_NO_USAGE)).toBeTruthy();
  });
});
