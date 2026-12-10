import { describe, expect, it } from "vitest";
import { parseCoords } from "../coords";

const near = (r: [number, number] | null, lat: number, lon: number) => {
  expect(r).not.toBeNull();
  expect(r![0]).toBeCloseTo(lat, 4);
  expect(r![1]).toBeCloseTo(lon, 4);
};

describe("coordenadas escritas a mano", () => {
  it("decimales con punto", () => near(parseCoords("11.2452, -73.5551"), 11.2452, -73.5551));
  it("decimales separados por espacio", () => near(parseCoords("11.2452 -73.5551"), 11.2452, -73.5551));
  it("coma decimal con punto y coma", () => near(parseCoords("11,2452; -73,5551"), 11.2452, -73.5551));
  it("grados, minutos y segundos con O", () => near(parseCoords(`11°14'43" N 73°33'18" O`), 11.245278, -73.555));
  it("grados, minutos y segundos con W y comillas tipográficas", () => near(parseCoords("11°14′43″N, 73°33′18″W"), 11.245278, -73.555));
  it("sin símbolos pero con hemisferios", () => near(parseCoords("11 14 43 N 73 33 18 W"), 11.245278, -73.555));
  it("hemisferio delante y minutos decimales", () => near(parseCoords("N 11°14.7' W 73°33.3'"), 11.245, -73.555));
  it("sur y este", () => near(parseCoords(`33°52'S 151°12'E`), -33.8667, 151.2));
  it("longitud primero si la letra lo dice", () => near(parseCoords(`W 73°33'18" N 11°14'43"`), 11.245278, -73.555));
  it("no confunde texto ni valores fuera de rango", () => {
    expect(parseCoords("Palomino")).toBeNull();
    expect(parseCoords("AR-0003")).toBeNull();
    expect(parseCoords("95, 10")).toBeNull();
    expect(parseCoords("2024 2025")).toBeNull();
  });
});
