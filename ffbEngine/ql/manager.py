"""Manager and registry for all .ql surface and vehicle profiles."""

import os
import glob
from typing import Dict, List, Optional
from .models import QLSurfaceModel, QLVehicleModel
from .parser import QLParser


class QLManager:
    """Central registry and profile loader for .ql files."""

    def __init__(self, base_dir: Optional[str] = None):
        if base_dir is None:
            # Check modern ffbEngine/qlDatabase first
            cand = os.path.join(os.path.dirname(os.path.dirname(__file__)), "qlDatabase")
            if os.path.isdir(cand):
                base_dir = cand
            else:
                base_dir = os.path.join(os.path.dirname(__file__), "database")
        self.base_dir = os.path.abspath(base_dir)
        self.surfaces_dir = os.path.join(self.base_dir, "surfaces")
        self.vehicles_dir = os.path.join(self.base_dir, "vehicles")

        self.surfaces: Dict[str, QLSurfaceModel] = {}
        self.vehicles: Dict[str, QLVehicleModel] = {}

        self.active_surface_id: str = "asphalt_highway"
        self.active_vehicle_id: str = "fendt_724_vario"

        # Load database
        self.load_all()

    def load_all(self):
        """Scans surfaces and vehicles directories and loads all .ql files."""
        self.surfaces.clear()
        self.vehicles.clear()

        # Load surfaces
        if os.path.isdir(self.surfaces_dir):
            for fpath in glob.glob(os.path.join(self.surfaces_dir, "*.ql")):
                try:
                    surf = QLParser.load_surface(fpath)
                    self.surfaces[surf.id] = surf
                except Exception as e:
                    print(f"[QLManager] Błąd ładowania nawierzchni {fpath}: {e}")

        # Load vehicles
        if os.path.isdir(self.vehicles_dir):
            for fpath in glob.glob(os.path.join(self.vehicles_dir, "*.ql")):
                try:
                    veh = QLParser.load_vehicle(fpath)
                    self.vehicles[veh.id] = veh
                except Exception as e:
                    print(f"[QLManager] Błąd ładowania pojazdu {fpath}: {e}")

        # Ensure default fallbacks exist
        if "asphalt_highway" not in self.surfaces:
            self.surfaces["asphalt_highway"] = QLSurfaceModel(
                id="asphalt_highway",
                name="Gładki Asfalt / Smooth Highway",
                category="asphalt",
                roughness_freq=7.3,
                roughness_amp=45.0,
                bump_freq=1.8,
                bump_amp=90.0,
                low_torque_boost=1.35,
            )
        if "fendt_724_vario" not in self.vehicles:
            self.vehicles["fendt_724_vario"] = QLVehicleModel(
                id="fendt_724_vario",
                name="Fendt 724 Vario Gen6",
                category="tractor_medium",
                mass_tonnes=7.9,
                engine_cylinders=6,
                power_steering_boost=0.88,
                torque_scale_low_nm=1.40,
            )

    def get_surface(self, surface_id: str) -> QLSurfaceModel:
        return self.surfaces.get(surface_id, self.surfaces.get(self.active_surface_id, next(iter(self.surfaces.values()))))

    def get_vehicle(self, vehicle_id: str) -> QLVehicleModel:
        return self.vehicles.get(vehicle_id, self.vehicles.get(self.active_vehicle_id, next(iter(self.vehicles.values()))))

    def set_active_surface(self, surface_id: str):
        if surface_id in self.surfaces:
            self.active_surface_id = surface_id

    def set_active_vehicle(self, vehicle_id: str):
        if vehicle_id in self.vehicles:
            self.active_vehicle_id = vehicle_id

    def list_surface_ids(self) -> List[str]:
        return sorted(list(self.surfaces.keys()))

    def list_vehicle_ids(self) -> List[str]:
        return sorted(list(self.vehicles.keys()))
