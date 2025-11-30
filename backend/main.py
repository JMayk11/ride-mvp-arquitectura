from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session, relationship
from datetime import datetime
import random
import os

# --- 1. CONFIGURACIÓN INFRAESTRUCTURA ---
DATABASE_URL = "postgresql://ride_user:ride_password@localhost:5432/ride_db"
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# --- 2. MODELOS DE DATOS ---
class Usuario(Base):
    __tablename__ = "usuarios"
    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String)
    rol = Column(String)
    vehiculo = Column(String, nullable=True)
    calificacion = Column(Float, default=5.0)

class Viaje(Base):
    __tablename__ = "viajes"
    id = Column(Integer, primary_key=True, index=True)
    origen = Column(String)
    destino = Column(String)
    precio = Column(Float)
    metodo_pago = Column(String)
    estado = Column(String) # SOLICITADO, EN_CURSO, FINALIZADO, CANCELADO
    fecha = Column(DateTime, default=datetime.utcnow)
    estrellas = Column(Integer, nullable=True) # Calificación del viaje
    
    pasajero_id = Column(Integer, ForeignKey("usuarios.id"))
    conductor_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    
    pasajero = relationship("Usuario", foreign_keys=[pasajero_id])
    conductor = relationship("Usuario", foreign_keys=[conductor_id])

# Crear tablas automáticamente
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Ride API Final")

# CORS para seguridad
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()

# --- 3. DTOs (Esquemas de Entrada) ---
class SolicitudViaje(BaseModel):
    pasajero_id: int
    origen: str
    destino: str
    metodo_pago: str

class GestionViaje(BaseModel):
    viaje_id: int
    conductor_id: int = None
    nuevo_estado: str 

class Calificacion(BaseModel):
    viaje_id: int
    estrellas: int

# --- 4. ENDPOINTS API (Prefijo /api) ---

@app.post("/api/setup")
def setup(db: Session = Depends(get_db)):
    """Carga datos de prueba si la base de datos está vacía"""
    if db.query(Usuario).count() == 0:
        db.add_all([
            Usuario(id=1, nombre="Pasajero Demo", rol="PASAJERO", calificacion=4.8),
            Usuario(id=2, nombre="Juan Pérez", rol="CONDUCTOR", vehiculo="Toyota Yaris (Gris)", calificacion=4.9),
            Usuario(id=3, nombre="Ana Silva", rol="CONDUCTOR", vehiculo="Kia Morning (Rojo)", calificacion=5.0)
        ])
        db.commit()
    return {"ok": True}

@app.post("/api/viajes/solicitar")
def solicitar(solicitud: SolicitudViaje, db: Session = Depends(get_db)):
    # Autocorrección: Crear pasajero si no existe
    if not db.query(Usuario).filter(Usuario.id == solicitud.pasajero_id).first():
        db.add(Usuario(id=1, nombre="Pasajero Demo", rol="PASAJERO"))
        db.commit()

    precio = random.randint(3000, 12000)
    nuevo = Viaje(
        pasajero_id=solicitud.pasajero_id, 
        origen=solicitud.origen, 
        destino=solicitud.destino, 
        precio=precio, 
        metodo_pago=solicitud.metodo_pago, 
        estado="SOLICITADO"
    )
    db.add(nuevo)
    db.commit()
    db.refresh(nuevo)
    
    # Retornamos datos completos para la UI
    return {
        "id": nuevo.id, 
        "precio": precio, 
        "estado": "SOLICITADO",
        "conductor_simulado": "Buscando...",
    }

@app.get("/api/viajes/pendientes")
def pendientes(db: Session = Depends(get_db)):
    """Lista viajes solicitados para el conductor"""
    viajes = db.query(Viaje).filter(Viaje.estado == "SOLICITADO").all()
    return [{
        "id": v.id, 
        "origen": v.origen, 
        "destino": v.destino, 
        "precio": v.precio, 
        "pago": v.metodo_pago, 
        "pasajero": v.pasajero.nombre if v.pasajero else "Anónimo"
    } for v in viajes]

@app.put("/api/viajes/gestionar")
def gestionar(datos: GestionViaje, db: Session = Depends(get_db)):
    """Permite Aceptar, Cancelar o Finalizar un viaje"""
    viaje = db.query(Viaje).filter(Viaje.id == datos.viaje_id).first()
    if not viaje: raise HTTPException(404, "Viaje no encontrado")
    
    viaje.estado = datos.nuevo_estado
    
    # Solo asignamos conductor si se está aceptando el viaje
    if datos.nuevo_estado == "EN_CURSO" and datos.conductor_id:
        viaje.conductor_id = datos.conductor_id
        
    db.commit()
    return {"ok": True}

@app.put("/api/viajes/calificar")
def calificar(datos: Calificacion, db: Session = Depends(get_db)):
    viaje = db.query(Viaje).filter(Viaje.id == datos.viaje_id).first()
    if not viaje: raise HTTPException(404, "Viaje no encontrado")
    
    viaje.estrellas = datos.estrellas
    db.commit()
    return {"mensaje": "Calificación guardada"}

@app.get("/api/historial")
def historial(db: Session = Depends(get_db)):
    """Historial completo para trazabilidad"""
    viajes = db.query(Viaje).order_by(Viaje.id.desc()).all()
    return [{
        "id": v.id, 
        "origen": v.origen, 
        "destino": v.destino, 
        "precio": v.precio, 
        "estado": v.estado, 
        "pago": v.metodo_pago, 
        "estrellas": v.estrellas,
        "conductor": v.conductor.nombre if v.conductor else "Sin Asignar"
    } for v in viajes]

# --- 5. SERVIR FRONTEND ---
app.mount("/", StaticFiles(directory="frontend", html=True), name="static")