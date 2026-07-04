"""Entry point for Apify Actor - handles async main()."""
import asyncio
from .main import main

asyncio.run(main())
