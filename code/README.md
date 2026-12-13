# Symptom Navigator (COMP463 term project)

A healthcare chatbot that asks about a user's complaints and gives a preliminary recommendation on
which level of care / specialist to look for. **It does not diagnose and does not replace a doctor.**
All medical parameters are illustrative team-authored values, not clinically validated.

## Run
    python3 -m symptom_bot            # command-line chat (type 'why', 'restart', 'quit')
    python3 -m symptom_bot --web      # browser UI at http://localhost:8000
    python3 -m unittest discover -s tests          # 27 tests
    python3 -m symptom_bot.evaluate                # evaluation on 46 synthetic vignettes -> results/

Run from inside the code/ folder. Python 3.10+, standard library only (matplotlib only if you redraw the figure).

## Files
- symptom_bot/kb.py        symptoms, care areas (priors/likelihoods), production rules, red-flag screens
- symptom_bot/nlu.py       keyword understanding with negation; yes/no, age, duration, severity; flags unclear input and stray numbers
- symptom_bot/engine.py    forward chaining, naive Bayes, information gain, goal-driven follow-ups
- symptom_bot/dialogue.py  conversation state machine (re-asks unclear answers, never accepts gibberish), result text, 'why' trace, SOAP summary
- symptom_bot/cli.py, web.py   interfaces;  evaluate.py, vignettes.py  evaluation
- results/                 evaluation.json, confusion_matrices.png, sample_dialogues.txt
