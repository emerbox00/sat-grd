import { api } from "./api";
import { L } from "./i18n";
import type { Area } from "./types";

/** Archivar y eliminar un área. Solo los ve y los puede usar quien la creó (el servidor lo vuelve a comprobar). */
export const isOwner = (a: Pick<Area, "created_by">, userId?: string | null) => !!userId && a.created_by === userId;

/** Archivar: deja de mostrarse, pero se conserva completa y se puede restaurar. Devuelve true si se hizo. */
export async function archiveArea(a: Pick<Area, "id" | "name">): Promise<boolean> {
  if (!confirm(L(`¿Archivar «${a.name}»?\n\nDejará de aparecer en las listas y en el mapa. No se borra nada: la podrá ver en «Áreas archivadas», al final de la lista, y restaurarla cuando quiera.`,
    `Archive “${a.name}”?\n\nIt will stop showing in lists and on the map. Nothing is deleted: you will find it under “Archived areas”, at the end of the list, and can restore it whenever you want.`))) return false;
  await api.post(`/areas/${a.id}/archivar`);
  return true;
}

/** Eliminar para siempre. Devuelve true si se hizo; si el servidor no lo permite, lanza el error con la razón. */
export async function deleteArea(a: Pick<Area, "id" | "name">): Promise<boolean> {
  if (!confirm(L(`¿Eliminar «${a.name}» para siempre?\n\nSe borran el área, sus fotos, sus análisis, sus alertas y su cadena de registros. Esto no se puede deshacer.\n\nSi solo quiere dejar de verla, use «Archivar».`,
    `Delete “${a.name}” forever?\n\nThe area, its photos, analyses, alerts and chain of records are deleted. This cannot be undone.\n\nIf you only want to stop seeing it, use “Archive”.`))) return false;
  await api.del(`/areas/${a.id}`);
  return true;
}
