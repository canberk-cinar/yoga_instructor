# Mobile end-to-end flows (Maestro)

> Not run yet: they were written from the screen code and need a device or emulator to be verified.

Flows: `login.yaml`, `workout.yaml`, `booking.yaml` (the app language must be Turkish).

## Prerequisites

- [Maestro](https://docs.maestro.dev) and an Android emulator or device (or an iOS simulator on a Mac).
- A build of the app installed (`app.forma.mobile`), pointing at a test backend. Use a development or preview
  build (`eas.json`); Expo Go has a different app id. Set `EXPO_PUBLIC_API_URL` when building
  (`http://10.0.2.2:8000` reaches the host from the Android emulator).
- A verified, onboarded test member with a program that has a session today (for `workout.yaml`).
- A published trainer with a free online slot (for `booking.yaml`).

Never point the flows at production: they create workouts and bookings.

## Run

```bash
maestro test .maestro/login.yaml -e EMAIL=member@example.com -e PASSWORD='...'
maestro test .maestro/workout.yaml -e EMAIL=member@example.com -e PASSWORD='...'
maestro test .maestro/booking.yaml -e EMAIL=member@example.com -e PASSWORD='...' -e TRAINER='Elif Kaya' -e SLOT=09:00
```

A second booking run needs another free `SLOT`.
