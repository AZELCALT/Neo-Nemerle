using System;
using System.IO;
using System.Linq;
using Mono.Cecil;

internal static class ProofResource
{
    private const string ResourceName = "Nemerle.VerifiedContracts.v1";

    private static int Main(string[] args)
    {
        try
        {
            Transfer(args);
            return 0;
        }
        catch (Exception error) when (error is IOException or BadImageFormatException or InvalidOperationException)
        {
            Console.Error.WriteLine(error.Message);
            return 1;
        }
    }

    private static void Transfer(string[] args)
    {
        using var assembly = AssemblyDefinition.ReadAssembly(args[1]);
        var resources = assembly.MainModule.Resources;
        if (args[0] == "read")
        {
            var resource = resources.OfType<EmbeddedResource>()
                .SingleOrDefault(item => item.Name == ResourceName)
                ?? throw new InvalidDataException("This assembly has no verified contract resource.");
            File.WriteAllBytes(args[2], resource.GetResourceData());
            Console.WriteLine(assembly.Name.Name);
            return;
        }

        if (args[0] != "write" || resources.Any(item => item.Name == ResourceName))
            throw new InvalidDataException("Cannot replace a verified contract resource.");
        if (assembly.Name.HasPublicKey || assembly.Modules.Count != 1)
            throw new InvalidDataException("Proof embedding requires an unsigned, single-module assembly.");
        resources.Add(new EmbeddedResource(ResourceName, ManifestResourceAttributes.Private,
            File.ReadAllBytes(args[2])));
        assembly.Write(args[3]);
    }
}
