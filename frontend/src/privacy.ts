import { L } from "./i18n";

/** Debe coincidir con PRIVACY_VERSION en backend/app/api/auth.py. Si el texto cambia, cambia la versión
 *  y quien se registre después acepta el texto nuevo. */
export const PRIVACY_VERSION = "2026-12-06c";
export const RESPONSIBLE = { name: "Emerson Martínez Palacios", email: "emerbox00@gmail.com" };

/** Aviso genérico: el sistema puede usarse en cualquier país, así que no cita una ley en particular. */
export function privacySections(): { h: string; p: string[] }[] {
  return [
    {
      h: L("Quién responde por sus datos", "Who is responsible for your data"),
      p: [L(`${RESPONSIBLE.name}, desarrollador de SAT-GRD. Correo: ${RESPONSIBLE.email}.`,
        `${RESPONSIBLE.name}, developer of SAT-GRD. Email: ${RESPONSIBLE.email}.`)],
    },
    {
      h: L("Qué datos se guardan", "What data is kept"),
      p: [
        L("Nombre, correo, contraseña (guardada cifrada, nadie puede leerla), teléfono si lo escribe, y el rol que pidió.", "Name, email, password (stored hashed; nobody can read it), phone if you give it, and the role you asked for."),
        L("Por cada foto: la imagen, la hora, la ubicación del teléfono, la precisión del GPS, la nota que escriba y si usted es habitante o visitante del lugar.", "For each photo: the image, the time, the phone's location, the GPS accuracy, the note you write and whether you live in the place or are visiting."),
        L("La fecha en que aceptó este aviso y si autorizó que lo contacten.", "The date you accepted this notice and whether you allowed being contacted."),
      ],
    },
    {
      h: L("Para qué se usan", "What they are used for"),
      p: [
        L("Para documentar lo que pasa en el territorio con evidencia que se pueda comprobar, y para saber quién aportó cada foto.", "To document what happens in the territory with evidence that can be checked, and to know who contributed each photo."),
        L("Los expedientes públicos y la verificación nunca muestran su nombre ni su contacto. Solo dicen si la foto la tomó un habitante o un visitante del lugar.", "Public case files and verification never show your name or contact details. They only say whether the photo was taken by someone who lives there or by a visitor."),
        L("Su nombre lo ven las personas con rol de observador o de administrador. Su teléfono y su correo solo los ve el administrador.", "Your name is seen by people with the observer or administrator role. Your phone and email are only seen by the administrator."),
      ],
    },
    {
      h: L("Contacto de otras entidades", "Contact from other organisations"),
      p: [L("Solo si marca la casilla correspondiente, sus datos de contacto podrán compartirse con entidades públicas o privadas que trabajen sobre el problema documentado, para que puedan comunicarse con usted. Puede retirar ese permiso cuando quiera desde «Mi cuenta».",
        "Only if you tick the corresponding box, your contact details may be shared with public or private organisations working on the documented problem, so they can get in touch with you. You can withdraw that permission at any time from “My account”.")],
    },
    {
      h: L("Sus derechos", "Your rights"),
      p: [
        L("Puede conocer, corregir o actualizar sus datos desde «Mi cuenta». Para pedir que se borren, escriba al correo de arriba.", "You can see, correct or update your data from “My account”. To ask for them to be deleted, write to the email above."),
        L("Si pide el borrado, se eliminan su nombre, correo y teléfono. Las fotos que ya forman parte de un expediente se conservan sin datos personales, porque el expediente firmado no puede alterarse.", "If you ask for deletion, your name, email and phone are removed. Photos already in a case file are kept without personal data, because the signed case file cannot be altered."),
      ],
    },
    {
      h: L("Dónde se guardan", "Where they are stored"),
      p: [L("En servidores de proveedores de nube (base de datos y alojamiento) que pueden estar fuera de su país. Los datos no se venden ni se usan para publicidad.", "On cloud providers' servers (database and hosting) that may be outside your country. The data are not sold or used for advertising.")],
    },
  ];
}
