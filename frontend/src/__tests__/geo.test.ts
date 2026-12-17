import { describe, expect, it } from "vitest";
import { detectArea, distanceM } from "../capture/geo";

const sq = { type: "Polygon", coordinates: [[[-70.01, 5.0], [-70.0, 5.0], [-70.0, 5.01], [-70.01, 5.01], [-70.01, 5.0]]] } as const;

describe("área por GPS", () => {
  it("dentro, cerca y lejos", () => {
    expect(distanceM(sq as never, 5.005, -70.005)).toBe(0);
    const d = distanceM(sq as never, 5.0105, -70.005);
    expect(d).toBeGreaterThan(50); expect(d).toBeLessThan(60);
    const areas = [{ id: "a", geometry: sq as never }];
    expect(detectArea(areas, 5.005, -70.005)?.area.id).toBe("a");
    expect(detectArea(areas, 5.0105, -70.005)?.m).toBeGreaterThan(0);
    expect(detectArea(areas, 5.2, -70.005)).toBeNull();
  });
});
