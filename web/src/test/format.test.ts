import { daysBetween, pct, shortDate, weekLabel } from "../format";

test("shortDate formats calendar dates without timezone drift", () => {
  expect(shortDate("2026-10-01")).toBe("Oct 1");
  expect(shortDate("2026-12-31T23:00:00")).toBe("Dec 31");
  expect(shortDate(null)).toBe("—");
});

test("weekLabel spans Monday to Sunday", () => {
  expect(weekLabel("2026-11-30")).toBe("Nov 30 – Dec 6");
});

test("pct handles null and digits", () => {
  expect(pct(null)).toBe("—");
  expect(pct(89.46, 1)).toBe("89.5%");
  expect(pct(100)).toBe("100%");
});

test("daysBetween counts whole days", () => {
  expect(daysBetween("2026-10-01", "2026-10-15")).toBe(14);
});
