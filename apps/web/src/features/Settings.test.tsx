// @vitest-environment jsdom
import { expect, test, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { Category, cents, dollars } from "./Settings";
import { money } from "../ui";

test("transport preserves cents without numeric conversion", () => {
  expect(money("-900719925474099399")).toBe("−$9,007,199,254,740,993.99");
  expect(cents("")).toBeNull();
  expect(cents("0")).toBe("0");
  expect(cents("-0.01")).toBe("-1");
  expect(dollars("-1")).toBe("-0.01");
  expect(() => cents("0.001")).toThrow();
});
test("unknown remains explicit until owner maps account", () => {
  const change = vi.fn();
  render(<Category value={null} change={change} />);
  const select = screen.getByRole("combobox", {
    name: "Category",
  }) as HTMLSelectElement;
  expect(select.value).toBe("");
  fireEvent.change(select, { target: { value: "employer" } });
  expect(change).toHaveBeenCalledWith("employer");
});
