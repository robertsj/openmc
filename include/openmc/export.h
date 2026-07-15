#ifndef OPENMC_EXPORT_H
#define OPENMC_EXPORT_H

#if defined(_WIN32) && defined(OPENMC_DLL_EXPORTS)
#define OPENMC_API __declspec(dllexport)
#elif defined(_WIN32)
#define OPENMC_API __declspec(dllimport)
#else
#define OPENMC_API
#endif

#endif // OPENMC_EXPORT_H
