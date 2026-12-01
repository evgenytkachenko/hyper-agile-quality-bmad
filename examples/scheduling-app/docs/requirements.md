# Scheduling requirements (synthetic)

- R1: A room cannot hold two appointments whose times overlap. Back-to-back appointments are allowed:
  one may start exactly when another ends.
- R2: A client can view and cancel only their own appointments. An admin can view and cancel any.
- R3: Nothing is saved until the client confirms.
- R4: A booked or cancelled appointment is still booked or cancelled after the service restarts.
- R5: A client may cancel shortly before the appointment.
