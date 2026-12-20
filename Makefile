# Used by `sam build` (BuildMethod: makefile) so the Lambda ships the SAME solver/ package Django uses.
build-SolveFunction:
	mkdir -p "$(ARTIFACTS_DIR)/solver"
	cp aws/lambdas/solve/app.py "$(ARTIFACTS_DIR)/app.py"
	cp solver/__init__.py solver/engine.py "$(ARTIFACTS_DIR)/solver/"
