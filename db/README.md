# db

`init/01-databases.sql` runs once, when the MySQL volume is first created. It makes one
database per service and grants the `travel` user access. Tables are created by each service
on startup (SQLAlchemy `create_all`), and seed data is loaded automatically when a service
finds its tables empty.

- Host access for tests and DB tools: `localhost:3307`, user `travel` / `travelpass`.
- Reset data without recreating the volume: `make seed`.
- Start from scratch: `make clean && make up`.
