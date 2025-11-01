#!/usr/bin/env python3
import sqlite3
import os
import sys
import csv
import json
from datetime import datetime, timedelta
from typing import List, Tuple, Optional

DB_PATH = "coworking.db"
DATE_FORMAT = "%m-%d-%Y"
TURNS = ["Matutino", "Vespertino", "Nocturno"]

def init_db(conn: sqlite3.Connection) -> None:
    """Crea las tablas si no existen."""
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS clientes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT NOT NULL,
        apellidos TEXT NOT NULL
    )
    """)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS salas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT NOT NULL,
        cupo INTEGER NOT NULL CHECK(cupo > 0)
    )
    """)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS reservaciones (
        folio INTEGER PRIMARY KEY AUTOINCREMENT,
        id_cliente INTEGER NOT NULL,
        id_sala INTEGER NOT NULL,
        fecha TEXT NOT NULL,
        turno TEXT NOT NULL,
        evento TEXT NOT NULL,
        estado TEXT NOT NULL DEFAULT 'ACTIVA',
        FOREIGN KEY(id_cliente) REFERENCES clientes(id),
        FOREIGN KEY(id_sala) REFERENCES salas(id)
    )
    """)
    conn.commit()

def open_db(path: str = DB_PATH) -> sqlite3.Connection:
    """Abre la base de datos, indica si es estado inicial vacío."""
    exists = os.path.exists(path)
    conn = sqlite3.connect(path)
    init_db(conn)
    if not exists:
        print("No se encontró una versión anterior. Iniciando con estado inicial vacío.")
    return conn

def input_date(prompt: str, default_today: bool = False) -> Optional[datetime]:
    """Lee una fecha en formato mm-dd-aaaa, retorna datetime o None si canceló."""
    while True:
        s = input(prompt).strip()
        if s == "" and default_today:
            return datetime.now()
        if s.lower() in ("cancelar", "c"):
            return None
        try:
            d = datetime.strptime(s, DATE_FORMAT)
            return d
        except ValueError:
            print(f"Formato inválido. Usa {DATE_FORMAT} (ej: 10-31-2025) o escribe 'cancelar' para salir.")

def listar_clientes(conn: sqlite3.Connection) -> List[Tuple[int,str,str]]:
    cur = conn.cursor()
    cur.execute("SELECT id, nombre, apellidos FROM clientes ORDER BY apellidos, nombre")
    rows = cur.fetchall()
    if rows:
        print("Clientes registrados:")
        print("{:<6} {:<20} {:<20}".format("Clave","Apellidos","Nombre"))
        for r in rows:
            print("{:<6} {:<20} {:<20}".format(r[0], r[2], r[1]))
    else:
        print("No hay clientes registrados.")
    return rows

def listar_salas_disponibles(conn: sqlite3.Connection, fecha_str: str, turno: str) -> List[Tuple[int,str,int]]:
    cur = conn.cursor()
    cur.execute("SELECT id, nombre, cupo FROM salas")
    salas = cur.fetchall()
    disponibles = []
    for s in salas:
        cur.execute("""
        SELECT count(*) FROM reservaciones
        WHERE id_sala=? AND fecha=? AND turno=? AND estado='ACTIVA'
        """, (s[0], fecha_str, turno))
        cnt = cur.fetchone()[0]
        if cnt == 0:
            disponibles.append(s)
    return disponibles

def registrar_cliente(conn: sqlite3.Connection) -> None:
    nombre = input("Nombre: ").strip()
    if not nombre:
        print("El nombre no puede omitirse.")
        return
    apellidos = input("Apellidos: ").strip()
    if not apellidos:
        print("Los apellidos no pueden omitirse.")
        return
    cur = conn.cursor()
    cur.execute("INSERT INTO clientes (nombre, apellidos) VALUES (?, ?)", (nombre, apellidos))
    conn.commit()
    print(f"Cliente registrado con clave {cur.lastrowid}.")

def registrar_sala(conn: sqlite3.Connection) -> None:
    nombre = input("Nombre de la sala: ").strip()
    if not nombre:
        print("El nombre de la sala no puede omitirse.")
        return
    try:
        cupo = int(input("Cupo (entero > 0): ").strip())
        if cupo <= 0:
            raise ValueError()
    except ValueError:
        print("Cupo inválido. Debe ser entero mayor a cero.")
        return
    cur = conn.cursor()
    cur.execute("INSERT INTO salas (nombre, cupo) VALUES (?, ?)", (nombre, cupo))
    conn.commit()
    print(f"Sala registrada con clave {cur.lastrowid}.")

def seleccionar_cliente(conn: sqlite3.Connection) -> Optional[int]:
    rows = listar_clientes(conn)
    if not rows:
        print("Registra clientes primero.")
        return None
    while True:
        s = input("Ingrese la clave del cliente (o 'cancelar'): ").strip()
        if s.lower() in ("cancelar", "c"):
            return None
        try:
            k = int(s)
        except ValueError:
            print("Clave inválida.")
            continue
        cur = conn.cursor()
        cur.execute("SELECT id FROM clientes WHERE id=?", (k,))
        if cur.fetchone():
            return k
        else:
            print("Clave no existe. Vuelve a intentarlo.")
            listar_clientes(conn)

def reservar_sala(conn: sqlite3.Connection) -> None:
    cliente_id = seleccionar_cliente(conn)
    if cliente_id is None:
        return
    today = datetime.now()
    fecha = input_date(f"Ingrese fecha a reservar ({DATE_FORMAT}), mínimo 2 días después: ")
    if fecha is None:
        print("Operación cancelada.")
        return
    min_fecha = today + timedelta(days=2)
    if fecha.date() < min_fecha.date():
        print(f"La fecha debe ser al menos {min_fecha.strftime(DATE_FORMAT)} o después.")
        return
    if fecha.weekday() == 6:
        sugerida = fecha + timedelta(days=1)
        print(f"La fecha solicitada es domingo. Se propone el lunes siguiente: {sugerida.strftime(DATE_FORMAT)}")
        resp = input("Aceptar fecha propuesta? (s/n): ").strip().lower()
        if resp == "s":
            fecha = sugerida
        else:
            fecha = input_date("Ingresa otra fecha válida: ")
            if fecha is None:
                print("Operación cancelada.")
                return
            if fecha.weekday() == 6:
                print("No se pueden hacer reservaciones en domingo.")
                return
    fecha_str = fecha.strftime(DATE_FORMAT)
    print("Turnos disponibles:")
    disponibles_por_turno = {}
    for turno in TURNS:
        disponibles = listar_salas_disponibles(conn, fecha_str, turno)
        disponibles_por_turno[turno] = disponibles
        print(f"{turno}: {len(disponibles)} salas disponibles")
    turno_sel = input("Seleccione turno (Matutino/Vespertino/Nocturno): ").strip().capitalize()
    if turno_sel not in TURNS:
        print("Turno inválido.")
        return
    disponibles = disponibles_por_turno.get(turno_sel, [])
    if not disponibles:
        print("No hay salas disponibles en ese turno y fecha.")
        return
    print("Salas disponibles:")
    print("{:<6} {:<20} {:<6}".format("Clave","Nombre","Cupo"))
    for s in disponibles:
        print("{:<6} {:<20} {:<6}".format(s[0], s[1], s[2]))
    try:
        id_sala = int(input("Ingrese la clave de la sala a reservar: ").strip())
    except ValueError:
        print("Clave inválida.")
        return
    if not any(s[0] == id_sala for s in disponibles):
        print("Clave de sala no válida o no disponible.")
        return
    evento = input("Nombre del evento: ").strip()
    if not evento or evento.isspace():
        print("El nombre del evento no puede omitirse.")
        return
    cur = conn.cursor()
    cur.execute("""
    INSERT INTO reservaciones (id_cliente, id_sala, fecha, turno, evento, estado)
    VALUES (?, ?, ?, ?, ?, 'ACTIVA')
    """, (cliente_id, id_sala, fecha_str, turno_sel, evento))
    conn.commit()
    print(f"Reservación registrada. Folio: {cur.lastrowid}")

def mostrar_reservaciones_tabla(rows: List[Tuple]) -> None:
    if not rows:
        print("No hay reservaciones.")
        return
    print("{:<8} {:<6} {:<6} {:<12} {:<10} {:<20} {:<10}".format(
        "Folio","Cli","Sala","Fecha","Turno","Evento","Estado"))
    for r in rows:
        print("{:<8} {:<6} {:<6} {:<12} {:<10} {:<20} {:<10}".format(
            r[0], r[1], r[2], r[3], r[4], r[5][:20], r[6]))

def consultar_por_fecha(conn: sqlite3.Connection) -> None:
    fecha = input_date(f"Ingrese fecha para consulta ({DATE_FORMAT}) o Enter para hoy: ", default_today=True)
    if fecha is None:
        print("Operación cancelada.")
        return
    fecha_str = fecha.strftime(DATE_FORMAT)
    cur = conn.cursor()
    cur.execute("""
    SELECT r.folio, r.id_cliente, r.id_sala, r.fecha, r.turno, r.evento, r.estado
    FROM reservaciones r
    WHERE r.fecha=?
    ORDER BY r.turno, r.folio
    """, (fecha_str,))
    rows = cur.fetchall()
    mostrar_reservaciones_tabla(rows)
    if rows:
        opc = input("Exportar listado? (csv/json/excel/no): ").strip().lower()
        if opc in ("csv","json","excel"):
            export_reservaciones(rows, opc)
        else:
            print("No se exportó.")

def export_reservaciones(rows: List[Tuple], formato: str) -> None:
    filename_base = f"reservaciones_{datetime.now().strftime('%Y%m%d%H%M%S')}"
    header = ["folio","id_cliente","id_sala","fecha","turno","evento","estado"]
    if formato == "csv":
        fname = filename_base + ".csv"
        with open(fname, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            for r in rows:
                writer.writerow(r)
        print(f"Exportado a CSV: {fname}")
    elif formato == "json":
        fname = filename_base + ".json"
        data = [dict(zip(header, r)) for r in rows]
        with open(fname, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"Exportado a JSON: {fname}")
    elif formato == "excel":
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Font, Border, Side, Alignment
        except ImportError:
            print("Para exportar a Excel instala openpyxl: pip install openpyxl")
            return
        fname = filename_base + ".xlsx"
        wb = Workbook()
        ws = wb.active
        ws.title = "Reservaciones"
        ws.append(["Reporte de reservaciones"])
        ws.append([])
        ws.append(header)
        for r in rows:
            ws.append(list(r))
        header_row_idx = 3
        bold = Font(bold=True)
        thick = Border(bottom=Side(border_style="thick"))
        for col_idx in range(1, len(header)+1):
            cell = ws.cell(row=header_row_idx, column=col_idx)
            cell.font = bold
            cell.border = thick
            ws.column_dimensions[cell.column_letter].width = 15
        for row in ws.iter_rows(min_row=header_row_idx+1, max_row=ws.max_row, min_col=1, max_col=len(header)):
            for cell in row:
                cell.alignment = Alignment(horizontal="center", vertical="center")
        wb.save(fname)
        print(f"Exportado a Excel: {fname}")
    else:
        print("Formato no soportado.")

def rango_reservaciones(conn: sqlite3.Connection) -> List[Tuple]:
    print("Ingrese rango de fechas para listar reservaciones.")
    inicio = input_date("Fecha inicio: ")
    if inicio is None:
        print("Operación cancelada.")
        return []
    fin = input_date("Fecha fin: ")
    if fin is None:
        print("Operación cancelada.")
        return []
    if fin < inicio:
        print("El rango es inválido: la fecha fin es anterior a la inicio.")
        return []
    cur = conn.cursor()
    cur.execute("""
    SELECT folio, id_cliente, id_sala, fecha, turno, evento, estado
    FROM reservaciones
    WHERE fecha BETWEEN ? AND ?
    ORDER BY fecha, turno
    """, (inicio.strftime(DATE_FORMAT), fin.strftime(DATE_FORMAT)))
    rows = cur.fetchall()
    mostrar_reservaciones_tabla(rows)
    return rows

def editar_evento(conn: sqlite3.Connection) -> None:
    rows = rango_reservaciones(conn)
    if not rows:
        return
    folios = [r[0] for r in rows]
    while True:
        s = input("Ingresa el folio del evento a modificar o 'cancelar': ").strip()
        if s.lower() in ("cancelar","c"):
            return
        try:
            fol = int(s)
        except ValueError:
            print("Folio inválido.")
            continue
        if fol not in folios:
            print("Folio no pertenece al rango mostrado.")
            continue
        nuevo = input("Nuevo nombre del evento: ").strip()
        if not nuevo or nuevo.isspace():
            print("El nombre del evento no puede omitirse.")
            continue
        cur = conn.cursor()
        cur.execute("UPDATE reservaciones SET evento=? WHERE folio=?", (nuevo, fol))
        conn.commit()
        print("Nombre del evento actualizado.")
        return

def cancelar_reservacion(conn: sqlite3.Connection) -> None:
    rows = rango_reservaciones(conn)
    if not rows:
        return
    folios = [r[0] for r in rows]
    while True:
        s = input("Ingresa el folio a cancelar o 'cancelar': ").strip()
        if s.lower() in ("cancelar","c"):
            return
        try:
            fol = int(s)
        except ValueError:
            print("Folio inválido.")
            continue
        if fol not in folios:
            print("Folio no pertenece al rango mostrado.")
            continue
        cur = conn.cursor()
        cur.execute("SELECT fecha, estado FROM reservaciones WHERE folio=?", (fol,))
        rec = cur.fetchone()
        if not rec:
            print("Reservación no encontrada.")
            return
        fecha = datetime.strptime(rec[0], DATE_FORMAT)
        today = datetime.now()
        if fecha.date() < (today + timedelta(days=2)).date():
            print("La reservación no puede cancelarse: requiere al menos 2 días de anticipación.")
            return
        if rec[1] == "CANCELADA":
            print("La reservación ya está cancelada.")
            return
        confirm = input("Confirmar cancelación? (s/n): ").strip().lower()
        if confirm != "s":
            print("Operación cancelada por el usuario.")
            return
        cur.execute("UPDATE reservaciones SET estado='CANCELADA' WHERE folio=?", (fol,))
        conn.commit()
        print("Reservación marcada como CANCELADA y disponibilidad recuperada.")
        return

def menu() -> None:
    conn = open_db()
    try:
        while True:
            print("\n--- Menú principal ---")
            print("1. Registrar reservación")
            print("2. Editar nombre del evento")
            print("3. Consultar reservaciones por fecha")
            print("4. Cancelar reservación")
            print("5. Registrar cliente")
            print("6. Registrar sala")
            print("7. Listar clientes")
            print("8. Listar salas")
            print("9. Salir")
            op = input("Elige opción: ").strip()
            if op == "1":
                reservar_sala(conn)
            elif op == "2":
                editar_evento(conn)
            elif op == "3":
                consultar_por_fecha(conn)
            elif op == "4":
                cancelar_reservacion(conn)
            elif op == "5":
                registrar_cliente(conn)
            elif op == "6":
                registrar_sala(conn)
            elif op == "7":
                listar_clientes(conn)
            elif op == "8":
                listar_salas(conn)
            elif op == "9":
                confirm = input("¿Confirmas que deseas salir? (s/n): ").strip().lower()
                if confirm == "s":
                    print("Saliendo...")
                    break
            else:
                print("Opción inválida.")
    finally:
        conn.close()

def listar_salas(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    cur.execute("SELECT id, nombre, cupo FROM salas ORDER BY nombre")
    rows = cur.fetchall()
    if rows:
        print("{:<6} {:<20} {:<6}".format("Clave","Nombre","Cupo"))
        for r in rows:
            print("{:<6} {:<20} {:<6}".format(r[0], r[1], r[2]))
    else:
        print("No hay salas registradas.")

if __name__ == "__main__":
    menu()
