from . import jobs, operators, preferences, properties, ui

# Order matters: operators and UI rely on the types registered before them.
_modules = (preferences, properties, operators, ui)


def register():
    for module in _modules:
        module.register()


def unregister():
    jobs.forget()
    for module in reversed(_modules):
        module.unregister()
