from datetime import datetime, timedelta, timezone

from sqlalchemy import update

from dh01.infrastructure.db.models import AuditEventRow
from tests.conftest import ID_ASESOR


def test_panel_calcula_carga_resolucion_y_vencidos(app, actores, caso_asignado):
    estudiante = actores["estudiante"]
    asesor = actores["asesor"]
    central = actores["coord_asesoria"]
    reportes = "/api/v1/reports"
    ruta_cerrado = f"/api/v1/cases/{caso_asignado['case_id']}"

    def crear_caso(*, enviar=True):
        r = estudiante.post(
            "/api/v1/cases",
            json={"title": "Consulta curricular", "description": "Consulta sobre el plan."},
        )
        assert r.status_code == 201
        caso = r.json()
        if enviar:
            r = estudiante.post(
                f"/api/v1/cases/{caso['case_id']}/submissions", version=caso["row_version"]
            )
            assert r.status_code == 200
            caso = r.json()
        return caso

    def carga_del_asesor():
        r = central.get(f"{reportes}/workload")
        assert r.status_code == 200
        return next(a["open_cases"] for a in r.json() if a["advisor_id"] == ID_ASESOR)

    assert carga_del_asesor() == 1
    vacio = central.get(f"{reportes}/operations").json()
    assert vacio["resolved_count"] == 0
    assert vacio["average_resolution_hours"] is None
    assert vacio["overdue_cases"] == []

    r = asesor.post(
        f"{ruta_cerrado}/resolutions",
        version=caso_asignado["row_version"],
        json={"resolution_category": "ORIENTACION_ENTREGADA"},
    )
    assert r.status_code == 200
    assert carga_del_asesor() == 0
    r = central.post(f"{ruta_cerrado}/closures", version=r.json()["row_version"])
    assert r.status_code == 200
    assert carga_del_asesor() == 0

    vencido = crear_caso()
    reciente = crear_caso()
    gestionado = crear_caso()
    crear_caso(enviar=False)
    ruta = f"/api/v1/cases/{gestionado['case_id']}"
    r = central.post(f"{ruta}/triage", version=gestionado["row_version"], json={"topic_id": "T-PLAN"})
    assert r.status_code == 200
    r = central.post(
        f"{ruta}/assignments", version=r.json()["row_version"], json={"advisor_id": ID_ASESOR}
    )
    assert r.status_code == 200
    assert asesor.post(f"{ruta}/start", version=r.json()["row_version"]).status_code == 200
    assert carga_del_asesor() == 1

    ahora = datetime.now(timezone.utc).replace(tzinfo=None)
    with app.state.container.session_factory.begin() as session:
        for caso_id, accion, dias in (
            (caso_asignado["case_id"], "CASE_SUBMIT", 10),
            (caso_asignado["case_id"], "CASE_RESOLVE", 8),
            (vencido["case_id"], "CASE_SUBMIT", 9),
            (reciente["case_id"], "CASE_SUBMIT", 2),
            (gestionado["case_id"], "CASE_SUBMIT", 12),
        ):
            session.execute(
                update(AuditEventRow)
                .where(AuditEventRow.case_id == caso_id, AuditEventRow.action == accion)
                .values(occurred_at=ahora - timedelta(days=dias))
            )

    r = central.get(f"{reportes}/operations")
    assert r.status_code == 200
    datos = r.json()
    assert datos["resolved_count"] == 1
    assert datos["average_resolution_hours"] == 48
    assert datos["active_count"] == 3
    assert datos["overdue_after_days"] == 7
    assert datos["overdue_count"] == 1
    assert [c["case_id"] for c in datos["overdue_cases"]] == [vencido["case_id"]]
    assert datos["overdue_cases"][0]["elapsed_days"] == 9
    assert central.get(f"{reportes}/operations?overdue_days=1").json()["overdue_count"] == 2
    assert central.get(f"{reportes}/operations?overdue_days=0").status_code == 422
    assert estudiante.get(f"{reportes}/operations").status_code == 403
    assert actores["coord_programa"].get(f"{reportes}/operations").status_code == 403
