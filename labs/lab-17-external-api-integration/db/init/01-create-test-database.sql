-- Runs once, when the database volume is first created. The test suite (lab 15) works in its own
-- database, so it can never touch the data you see in the API.
CREATE DATABASE taskapi_test OWNER taskapi;
