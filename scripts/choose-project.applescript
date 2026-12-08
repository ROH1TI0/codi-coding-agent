use scripting additions

on run argv
    set initialFolder to POSIX file (item 1 of argv)
    activate
    set projectFolder to (choose folder with prompt "Choose an existing project folder for Codi" default location initialFolder)
    return POSIX path of projectFolder
end run
