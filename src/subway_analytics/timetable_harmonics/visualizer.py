"""Deprecated Tkinter viewer for the timetable harmonics experiment.

Use ``subway_analytics.track_simulator`` for station-and-route simulations.
"""

import math

from .simulation import Simulation

try:
    import tkinter as tk
    from tkinter import messagebox, ttk
except ImportError as error:  # Tk is optional on some Python installations.
    tk = None
    messagebox = None
    ttk = None
    _tkinter_import_error = error
else:
    _tkinter_import_error = None


def create_demo_simulation(time_step: float = 0.01) -> Simulation:
    """Return a small, symmetric three-train example for the viewer."""
    simulation = Simulation(time_step=time_step)
    simulation.add_train("T1", position=0.0)
    simulation.add_train("T2", position=20.0)
    simulation.add_train("T3", position=40.0)
    simulation.add_spring("T1", "T2", stiffness=1.0, rest_length=10.0, damping=2.0)
    simulation.add_spring("T2", "T3", stiffness=1.0, rest_length=10.0, damping=2.0)
    return simulation


class TimetableHarmonicsVisualizer:
    """A small interactive editor and renderer for one-dimensional trains."""

    def __init__(self, root=None) -> None:
        if tk is None:
            raise RuntimeError(
                "Tkinter is not available in this Python installation. "
                "Install a Python build that includes Tcl/Tk."
            ) from _tkinter_import_error

        self.root = root or tk.Tk()
        self.root.geometry("1100x780")
        self.root.minsize(1000, 700)
        self.simulation = Simulation()
        self.initial_states: dict[str, tuple[float, float]] = {}
        self.running = False
        self.dragging_train: str | None = None
        self.train_tags: dict[str, str] = {}
        self.time_step_var = tk.StringVar(value="0.01")
        self.steps_per_frame_var = tk.StringVar(value="5")
        self.train_name_var = tk.StringVar(value="T1")
        self.train_position_var = tk.StringVar(value="0")
        self.train_mass_var = tk.StringVar(value="1")
        self.train_velocity_var = tk.StringVar(value="0")
        self.spring_a_var = tk.StringVar()
        self.spring_b_var = tk.StringVar()
        self.spring_stiffness_var = tk.StringVar(value="1")
        self.spring_rest_length_var = tk.StringVar(value="10")
        self.spring_damping_var = tk.StringVar(value="2")
        self.status_var = tk.StringVar(value="Add trains and connect them with springs.")

        self.root.title("Timetable harmonics — train spacing")
        self._build_widgets()
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self.root.after(16, self._tick)
        self._render()

    def _build_widgets(self) -> None:
        workspace = ttk.Frame(self.root, padding=10)
        workspace.pack(fill="both", expand=True)

        controls = ttk.Frame(workspace, width=300)
        controls.pack(side="left", fill="y")
        controls.pack_propagate(False)

        transport = ttk.LabelFrame(controls, text="Simulation", padding=8)
        transport.pack(fill="x", pady=(0, 8))
        self.run_button = ttk.Button(transport, text="Run", command=self._toggle_running)
        self.run_button.grid(row=0, column=0, sticky="ew", padx=2, pady=2)
        ttk.Button(transport, text="Step", command=self._step_once).grid(
            row=0, column=1, sticky="ew", padx=2, pady=2
        )
        ttk.Button(transport, text="Reset", command=self._reset).grid(
            row=0, column=2, sticky="ew", padx=2, pady=2
        )
        ttk.Button(transport, text="Load example", command=self._load_example).grid(
            row=1, column=0, columnspan=2, sticky="ew", padx=2, pady=2
        )
        ttk.Button(transport, text="Clear", command=self._clear).grid(
            row=1, column=2, sticky="ew", padx=2, pady=2
        )
        for column in range(3):
            transport.columnconfigure(column, weight=1)

        timing = ttk.LabelFrame(controls, text="Time and calculation", padding=8)
        timing.pack(fill="x", pady=(0, 8))
        self._add_entry(timing, "Time step (s)", self.time_step_var, 0)
        ttk.Button(timing, text="Apply", command=self._apply_time_step).grid(
            row=0, column=2, padx=(4, 0), pady=2
        )
        ttk.Label(timing, text="Steps per frame").grid(row=1, column=0, sticky="w", pady=2)
        ttk.Combobox(
            timing,
            textvariable=self.steps_per_frame_var,
            values=("1", "2", "5", "10", "25", "50"),
            state="readonly",
            width=8,
        ).grid(row=1, column=1, columnspan=2, sticky="ew", pady=2)
        timing.columnconfigure(1, weight=1)

        train_form = ttk.LabelFrame(controls, text="Add train", padding=8)
        train_form.pack(fill="x", pady=(0, 8))
        self._add_entry(train_form, "Name", self.train_name_var, 0)
        self._add_entry(train_form, "Position (m)", self.train_position_var, 1)
        self._add_entry(train_form, "Mass (kg)", self.train_mass_var, 2)
        self._add_entry(train_form, "Initial speed (m/s)", self.train_velocity_var, 3)
        ttk.Button(train_form, text="Add train", command=self._add_train).grid(
            row=4, column=0, columnspan=2, sticky="ew", pady=(5, 0)
        )
        train_form.columnconfigure(1, weight=1)

        spring_form = ttk.LabelFrame(controls, text="Add spring-damper", padding=8)
        spring_form.pack(fill="x", pady=(0, 8))
        self._add_choice(spring_form, "Train A", self.spring_a_var, 0)
        self._add_choice(spring_form, "Train B", self.spring_b_var, 1)
        self._add_entry(spring_form, "Stiffness k (N/m)", self.spring_stiffness_var, 2)
        self._add_entry(spring_form, "Rest length (m)", self.spring_rest_length_var, 3)
        self._add_entry(spring_form, "Damping c (N·s/m)", self.spring_damping_var, 4)
        ttk.Button(spring_form, text="Connect trains", command=self._add_spring).grid(
            row=5, column=0, columnspan=2, sticky="ew", pady=(5, 0)
        )
        spring_form.columnconfigure(1, weight=1)

        ttk.Label(
            controls,
            text="Drag a train along the unbounded line to reposition it.\n"
            "Boundaries and collision rules are not modeled.",
            wraplength=280,
            justify="left",
        ).pack(anchor="w", pady=(0, 8))
        ttk.Label(controls, textvariable=self.status_var, wraplength=280).pack(
            anchor="w", fill="x"
        )

        self.canvas = tk.Canvas(
            workspace, background="white", highlightthickness=1, highlightbackground="#b8b8b8"
        )
        self.canvas.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.canvas.bind("<B1-Motion>", self._drag_train)
        self.canvas.bind("<ButtonRelease-1>", self._end_drag)
        self.canvas.bind("<Configure>", lambda _event: self._render())

    @staticmethod
    def _add_entry(parent, label: str, variable, row: int) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=2)
        ttk.Entry(parent, textvariable=variable, width=10).grid(
            row=row, column=1, sticky="ew", pady=2
        )

    def _add_choice(self, parent, label: str, variable, row: int) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=2)
        ttk.Combobox(parent, textvariable=variable, state="readonly", width=10).grid(
            row=row, column=1, sticky="ew", pady=2
        )

    def _set_status(self, message: str) -> None:
        self.status_var.set(f"t = {self.simulation.time:.2f} s — {message}")

    def _apply_time_step(self) -> None:
        try:
            time_step = float(self.time_step_var.get())
            if not math.isfinite(time_step) or time_step <= 0:
                raise ValueError("Time step must be greater than zero.")
            self.simulation.time_step = time_step
        except ValueError as error:
            self._set_status(str(error) if str(error) else "Enter a valid time step.")
            return
        self._set_status(f"time step set to {time_step:g} s")

    def _add_train(self) -> None:
        try:
            name = self.train_name_var.get().strip()
            position = float(self.train_position_var.get())
            mass = float(self.train_mass_var.get())
            velocity = float(self.train_velocity_var.get())
            self.simulation.add_train(name, position, mass, velocity)
        except (ValueError, TypeError) as error:
            self._set_status(str(error) if str(error) else "Enter valid train values.")
            return

        self.initial_states[name] = (position, velocity)
        self.train_name_var.set(f"T{len(self.simulation.trains) + 1}")
        self.train_position_var.set(f"{position + 10:g}")
        self._refresh_train_choices()
        self._set_status(f"added train {name}")
        self._render()

    def _add_spring(self) -> None:
        try:
            spring = self.simulation.add_spring(
                self.spring_a_var.get(),
                self.spring_b_var.get(),
                float(self.spring_stiffness_var.get()),
                float(self.spring_rest_length_var.get()),
                float(self.spring_damping_var.get()),
            )
        except (ValueError, TypeError) as error:
            self._set_status(str(error) if str(error) else "Enter valid spring values.")
            return

        self._set_status(f"connected {spring.train_a} and {spring.train_b}")
        self._render()

    def _refresh_train_choices(self) -> None:
        names = tuple(self.simulation.trains)
        for child in self.root.winfo_children():
            self._set_combobox_values(child, names)
        if len(names) >= 2:
            if self.spring_a_var.get() not in names:
                self.spring_a_var.set(names[0])
            if self.spring_b_var.get() not in names or self.spring_b_var.get() == self.spring_a_var.get():
                self.spring_b_var.set(names[1])

    def _set_combobox_values(self, widget, names: tuple[str, ...]) -> None:
        for child in widget.winfo_children():
            if isinstance(child, ttk.Combobox) and child.cget("textvariable") in (
                str(self.spring_a_var),
                str(self.spring_b_var),
            ):
                child.configure(values=names)
            self._set_combobox_values(child, names)

    def _toggle_running(self) -> None:
        self.running = not self.running
        self.run_button.configure(text="Pause" if self.running else "Run")
        self._set_status("running" if self.running else "paused")

    def _step_once(self) -> None:
        self.running = False
        self.run_button.configure(text="Run")
        try:
            self.simulation.step()
        except (OverflowError, ValueError) as error:
            self._set_status(str(error))
            return
        self._set_status("advanced one step")
        self._render()

    def _reset(self) -> None:
        self.running = False
        self.run_button.configure(text="Run")
        for name, train in self.simulation.trains.items():
            train.position, train.velocity = self.initial_states[name]
        self.simulation.time = 0.0
        self._set_status("reset to starting positions")
        self._render()

    def _load_example(self) -> None:
        self.running = False
        self.run_button.configure(text="Run")
        self.simulation = create_demo_simulation(self.simulation.time_step)
        self.initial_states = {
            name: (train.position, train.velocity)
            for name, train in self.simulation.trains.items()
        }
        self._refresh_train_choices()
        self._set_status("loaded three-train example")
        self._render()

    def _clear(self) -> None:
        if not messagebox.askyesno("Clear simulation", "Remove all trains and springs?"):
            return
        self.running = False
        self.run_button.configure(text="Run")
        self.simulation = Simulation(time_step=self.simulation.time_step)
        self.initial_states.clear()
        self._refresh_train_choices()
        self._set_status("simulation cleared")
        self._render()

    def _tick(self) -> None:
        if self.running:
            try:
                self.simulation.step(int(self.steps_per_frame_var.get()))
            except (OverflowError, ValueError) as error:
                self.running = False
                self.run_button.configure(text="Run")
                self._set_status(f"stopped: {error}")
            else:
                self._set_status("running")
                self._render()
        self.root.after(16, self._tick)

    def _render(self) -> None:
        if not hasattr(self, "canvas") or not self.canvas.winfo_exists():
            return
        self.canvas.delete("all")
        self.train_tags.clear()
        width = max(self.canvas.winfo_width(), 2)
        height = max(self.canvas.winfo_height(), 2)
        left, right = 60.0, width - 30.0
        track_y = height * 0.67

        positions = [train.position for train in self.simulation.trains.values()]
        if positions:
            low, high = min(positions), max(positions)
            margin = max((high - low) * 0.2, 5.0)
            low -= margin
            high += margin
        else:
            low, high = -10.0, 10.0
        if high <= low:
            high = low + 1.0

        def to_x(position: float) -> float:
            return left + (position - low) * (right - left) / (high - low)

        def to_position(x: float) -> float:
            return low + (x - left) * (high - low) / (right - left)

        self._canvas_to_position = to_position
        self.canvas.create_line(left, track_y, right, track_y, fill="#555555", width=3, arrow=tk.LAST)
        self.canvas.create_text(
            left, track_y + 58, text="behind", anchor="w", fill="#666666"
        )
        self.canvas.create_text(
            right, track_y + 58, text="ahead →", anchor="e", fill="#666666"
        )

        for index, spring in enumerate(self.simulation.springs):
            train_a = self.simulation.trains[spring.train_a]
            train_b = self.simulation.trains[spring.train_b]
            x_a, x_b = to_x(train_a.position), to_x(train_b.position)
            spring_y = max(28.0, track_y - 35.0 - index * 22.0)
            self.canvas.create_line(x_a, spring_y, x_b, spring_y, fill="#5680a8", dash=(4, 3), width=2)
            self.canvas.create_line(x_a, spring_y, x_a, track_y - 15, fill="#a0b5c8")
            self.canvas.create_line(x_b, spring_y, x_b, track_y - 15, fill="#a0b5c8")
            extension = train_b.position - train_a.position - spring.rest_length
            force_on_b = -spring.stiffness * extension - spring.damping * (
                train_b.velocity - train_a.velocity
            )
            label = (
                f"{spring.train_a}—{spring.train_b}: k={spring.stiffness:g}, "
                f"L={spring.rest_length:g}, c={spring.damping:g}, Fᵦ={force_on_b:.2f} N"
            )
            self.canvas.create_text(
                (x_a + x_b) / 2,
                spring_y - 9,
                text=label,
                fill="#345a7a",
                font=("TkDefaultFont", 9),
            )

        forces = self.simulation.calculate_forces()
        for index, (name, train) in enumerate(self.simulation.trains.items()):
            x = to_x(train.position)
            tag = f"train_{index}"
            self.train_tags[name] = tag
            self.canvas.create_rectangle(
                x - 25,
                track_y - 14,
                x + 25,
                track_y + 14,
                fill="#f2c14e",
                outline="#694f0b",
                width=2,
                tags=(tag,),
            )
            self.canvas.create_text(
                x,
                track_y,
                text=name,
                fill="#222222",
                tags=(tag,),
            )
            self.canvas.create_text(
                x,
                track_y + 33,
                text=f"x={train.position:.2f} m  v={train.velocity:.2f} m/s\nF={forces[name]:.2f} N",
                font=("TkDefaultFont", 8),
                fill="#333333",
            )
            self.canvas.tag_bind(
                tag,
                "<ButtonPress-1>",
                lambda event, train_name=name: self._begin_drag(event, train_name),
            )

    def _begin_drag(self, _event, name: str) -> None:
        self.dragging_train = name

    def _drag_train(self, event) -> None:
        if self.dragging_train is None:
            return
        train = self.simulation.trains[self.dragging_train]
        train.position = self._canvas_to_position(event.x)
        train.velocity = 0.0
        self._render()

    def _end_drag(self, _event) -> None:
        if self.dragging_train is not None:
            self._set_status(f"moved {self.dragging_train}; velocity set to zero")
        self.dragging_train = None

    def _close(self) -> None:
        self.running = False
        self.root.destroy()


def main() -> None:
    """Launch the desktop viewer."""
    if tk is None:
        raise SystemExit(
            "Tkinter is not available. Install a Python build that includes Tcl/Tk."
        ) from _tkinter_import_error
    root = tk.Tk()
    TimetableHarmonicsVisualizer(root)
    root.mainloop()


if __name__ == "__main__":
    main()