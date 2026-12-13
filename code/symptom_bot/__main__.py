import sys

if "--web" in sys.argv:
    from .web import main as web_main
    web_main()
else:
    from .cli import main
    main()
