"""Inicio de sesión, registro propio con correo y gestión de personas.

El registro no confirma el correo (no hay servicio de envío configurado). Los roles de observador y de
capturador quedan activos de inmediato; administrador y revisor solo los asigna un administrador.
"""
import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import GUEST_EMAIL, Area, Observation, Organization, User, utcnow
from ..schemas import (LoginIn, MeUpdate, PasswordIn, RegisterIn, TokenOut, UserAdminOut, UserAdminUpdate,
                       UserCreateIn, UserOut)
from ..security import (AUTO_APPROVED, ROLES, SELF_ROLES, admin_only, client_key, create_token, current_user,
                        hash_password, login_limiter, sees_contact, sees_people, verify_password)
from ..services.audit import audit
from .common import can_see

router = APIRouter(prefix="/auth", tags=["autenticación"])
people = APIRouter(tags=["personas"])

# Debe coincidir con PRIVACY_VERSION en frontend/src/privacy.ts. Si cambia el aviso, cambia la versión.
PRIVACY_VERSION = "2026-12-06c"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[0-9+()\-\s.]{0,40}$")
RELATIONS = ("", "habitante", "visitante")


def _email(raw: str) -> str:
    e = raw.strip().lower()
    if not EMAIL_RE.match(e):
        raise HTTPException(422, "Escriba un correo válido")
    return e


def _phone(raw: str) -> str:
    p = raw.strip()
    if not PHONE_RE.match(p):
        raise HTTPException(422, "El teléfono solo puede tener números, espacios y los signos + ( ) -")
    return p


def _roles(raw: list[str], allowed) -> str:
    rs = [r for r in dict.fromkeys(raw) if r]
    if not rs or any(r not in allowed for r in rs):
        raise HTTPException(422, f"Roles válidos: {', '.join(allowed)}")
    return ",".join(r for r in ROLES if r in rs)


def self_roles() -> tuple:
    return SELF_ROLES


@router.get("/registro-opciones")
def register_options():
    """Qué roles se pueden pedir al registrarse."""
    return {"roles": list(self_roles()), "aviso": PRIVACY_VERSION}


def _out(u: User) -> UserOut:
    return UserOut.model_validate(u)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    login_limiter.check(client_key(request))
    user = db.scalars(select(User).where(User.email == body.email.strip().lower())).first()
    if user is None or not user.active or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Credenciales incorrectas")
    return TokenOut(token=create_token(user.id), user=_out(user), organization=user.organization.name)


@router.post("/visita", response_model=TokenOut)
def visit(request: Request, db: Session = Depends(get_db)):
    """Acceso de revisión: entra sin cuenta ni contraseña, solo para mirar. Todas las visitas comparten una cuenta
    con rol de revisor. Administración puede cerrarlo desactivando esa cuenta en «Personas»."""
    login_limiter.check(client_key(request))
    u = db.scalars(select(User).where(User.email == GUEST_EMAIL)).first()
    if u is None:
        org = db.scalars(select(Organization).order_by(Organization.created_at)).first()
        if org is None:
            raise HTTPException(503, "El sistema todavía no tiene organización configurada")
        # La contraseña es aleatoria y no se guarda en ninguna parte: por /login no se puede entrar con esta cuenta.
        u = User(org_id=org.id, email=GUEST_EMAIL, name="Visita de revisión", role="revisor",
                 password_hash=hash_password(secrets.token_urlsafe(32)))
        db.add(u)
        try:
            db.commit()
        except IntegrityError:  # otra visita la creó al mismo tiempo
            db.rollback()
            u = db.scalars(select(User).where(User.email == GUEST_EMAIL)).one()
    if not u.active:
        raise HTTPException(403, "El acceso de revisión está cerrado")
    return TokenOut(token=create_token(u.id), user=_out(u), organization=u.organization.name)


@router.get("/me", response_model=TokenOut)
def me(user: User = Depends(current_user)):
    return TokenOut(token="", user=_out(user), organization=user.organization.name)


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    login_limiter.check(client_key(request))
    if not body.accepts_privacy:
        raise HTTPException(422, "Para registrarse debe aceptar el aviso de tratamiento de datos")
    if body.privacy_version != PRIVACY_VERSION:
        raise HTTPException(409, "El aviso de tratamiento de datos cambió. Recargue la página y léalo de nuevo.")
    email = _email(body.email)
    if db.scalars(select(User).where(User.email == email)).first() is not None:
        raise HTTPException(409, "Ya existe una cuenta con ese correo")
    if body.default_relation not in RELATIONS:
        raise HTTPException(422, "La relación con el lugar debe ser habitante o visitante")
    requested = _roles(body.roles, self_roles())
    org = db.scalars(select(Organization).order_by(Organization.created_at)).first()
    if org is None:
        raise HTTPException(503, "El sistema todavía no tiene organización configurada")
    if email in settings.admin_emails:
        granted = "administrador,observador,capturador"
    else:
        granted = ",".join(r for r in requested.split(",") if r in AUTO_APPROVED)
    u = User(org_id=org.id, email=email, name=body.name.strip(), role=granted, requested_roles=requested,
             password_hash=hash_password(body.password), phone=_phone(body.phone),
             default_relation=body.default_relation, consent_version=PRIVACY_VERSION, consent_at=utcnow(),
             contact_consent=body.contact_consent, self_registered=True)
    db.add(u)
    db.flush()
    audit(db, u, "usuario", u.id, "registro", org_id=org.id, roles=granted, pedidos=requested,
          aviso=PRIVACY_VERSION, acepta_contacto=body.contact_consent)
    db.commit()
    return TokenOut(token=create_token(u.id), user=_out(u), organization=org.name)


@router.patch("/me", response_model=UserOut)
def update_me(body: MeUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.name is not None:
        user.name = body.name.strip()
    if body.phone is not None:
        user.phone = _phone(body.phone)
    if body.default_relation is not None:
        if body.default_relation not in RELATIONS:
            raise HTTPException(422, "La relación con el lugar debe ser habitante o visitante")
        user.default_relation = body.default_relation
    if body.contact_consent is not None:
        user.contact_consent = body.contact_consent
    if body.new_password:
        if not body.current_password or not verify_password(body.current_password, user.password_hash):
            raise HTTPException(403, "La contraseña actual no es correcta")
        user.password_hash = hash_password(body.new_password)
    audit(db, user, "usuario", user.id, "perfil_actualizado", org_id=user.org_id)
    db.commit()
    return _out(user)


# ---------------------------------------------------------------- administración de personas

def _admin_out(u: User) -> UserAdminOut:
    return UserAdminOut.model_validate(u)


def _get(db: Session, admin: User, uid: str) -> User:
    u = db.get(User, uid)
    if u is None or u.org_id != admin.org_id:
        raise HTTPException(404, "Persona no encontrada")
    return u


@people.get("/users", response_model=list[UserAdminOut])
def list_users(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    us = db.scalars(select(User).where(User.org_id == user.org_id).order_by(User.created_at.desc())).all()
    return [_admin_out(u) for u in us]


@people.post("/users", response_model=UserAdminOut, status_code=201)
def create_user(body: UserCreateIn, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    """Cuenta creada por administración, por ejemplo la del revisor de la convocatoria."""
    email = _email(body.email)
    if db.scalars(select(User).where(User.email == email)).first() is not None:
        raise HTTPException(409, "Ya existe una cuenta con ese correo")
    u = User(org_id=user.org_id, email=email, name=body.name.strip(), role=_roles(body.roles, ROLES),
             password_hash=hash_password(body.password), phone=_phone(body.phone))
    db.add(u)
    db.flush()
    audit(db, user, "usuario", u.id, "creado_por_admin", org_id=user.org_id, roles=u.role)
    db.commit()
    return _admin_out(u)


@people.patch("/users/{uid}", response_model=UserAdminOut)
def update_user(uid: str, body: UserAdminUpdate, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    u = _get(db, user, uid)
    if body.roles is not None and u.guest:
        raise HTTPException(409, "La cuenta de visita siempre es de solo lectura; puede desactivarla")
    if body.roles is not None:
        roles = _roles(body.roles, ROLES) if body.roles else ""
        if u.id == user.id and "administrador" not in roles.split(","):
            raise HTTPException(409, "No puede quitarse a sí mismo el rol de administrador")
        u.role = roles
        u.requested_roles = ""  # la solicitud queda resuelta (aprobada o no) con lo que decidió administración
    if body.active is not None:
        if u.id == user.id and not body.active:
            raise HTTPException(409, "No puede desactivar su propia cuenta")
        u.active = body.active
    audit(db, user, "usuario", u.id, "roles_cambiados", org_id=user.org_id, roles=u.role, activo=u.active)
    db.commit()
    return _admin_out(u)


@people.post("/users/{uid}/password", status_code=204)
def reset_password(uid: str, body: PasswordIn, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    """Sin envío de correos, quien olvida la contraseña la pide a administración, que fija una temporal."""
    u = _get(db, user, uid)
    u.password_hash = hash_password(body.password)
    audit(db, user, "usuario", u.id, "contrasena_restablecida", org_id=user.org_id)
    db.commit()


@people.delete("/users/{uid}", status_code=204)
def erase_user(uid: str, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    """Borra los datos personales cuando la persona lo pide. Sus fotos siguen en los expedientes, que nunca
    llevan nombres; en OBSERVAR quedan como «persona retirada»."""
    u = _get(db, user, uid)
    if u.id == user.id:
        raise HTTPException(409, "No puede borrar su propia cuenta")
    u.name, u.email, u.phone = "Persona retirada", f"retirada-{u.id}@satgrd.invalid", ""
    u.active, u.contact_consent, u.role, u.requested_roles = False, False, "", ""
    u.password_hash = hash_password(u.id + "x" * 16)
    audit(db, user, "usuario", u.id, "datos_borrados", org_id=user.org_id)
    db.commit()


# ---------------------------------------------------------------- quién aportó fotos a un área

@people.get("/areas/{area_id}/participantes")
def participants(area_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Personas que aportaron fotos de campo. Nombre y contacto solo para observador y administración; el
    resto ve únicamente si cada foto la tomó un habitante o un visitante."""
    area = db.get(Area, area_id)
    if not can_see(db, user, area):
        raise HTTPException(404, "Área no encontrada")
    rows = db.execute(
        select(Observation.created_by, Observation.author_relation, func.count(Observation.id))
        .where(Observation.area_id == area.id, Observation.origin == "captura_campo")
        .group_by(Observation.created_by, Observation.author_relation)).all()
    by_rel = {"habitante": 0, "visitante": 0, "": 0}
    for _, rel, n in rows:
        by_rel[rel if rel in by_rel else ""] += n
    out: dict = {"fotos_por_relacion": {"habitante": by_rel["habitante"], "visitante": by_rel["visitante"],
                                        "no_declarada": by_rel[""]}, "ve_personas": sees_people(user),
                 "ve_contacto": sees_contact(user)}
    if not sees_people(user):
        return out
    ids = {uid for uid, _, _ in rows if uid}
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(ids))).all()} if ids else {}
    persons: dict[str, dict] = {}
    for uid, rel, n in rows:
        u = users.get(uid)
        if u is None:
            continue
        contact = {"correo": u.email, "telefono": u.phone or None, "acepta_contacto": bool(u.contact_consent)} \
            if sees_contact(user) else {"correo": None, "telefono": None, "acepta_contacto": None}
        p = persons.setdefault(uid, {"id": uid, "nombre": u.name, **contact, "fotos": 0, "relaciones": []})
        p["fotos"] += n
        if rel and rel not in p["relaciones"]:
            p["relaciones"].append(rel)
    out["personas"] = sorted(persons.values(), key=lambda p: -p["fotos"])
    authors = db.execute(select(Observation.id, Observation.created_by)
                         .where(Observation.area_id == area.id, Observation.origin == "captura_campo")).all()
    out["autor_por_foto"] = {oid: uid for oid, uid in authors if uid in persons}
    return out
