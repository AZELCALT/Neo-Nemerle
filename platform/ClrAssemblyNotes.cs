using System;
using System.IO;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;

namespace Nemerle.Platform
{
    /// <summary>What an assembly file says of itself in AssemblyMetadata attributes, read without loading it.</summary>
    public static class ClrAssemblyNotes
    {
        /// <summary>The first value under this key that is not blank, or null.</summary>
        public static string Metadata(string path, string key)
        {
            using (var pe = new PEReader(File.OpenRead(path)))
            {
                if (!pe.HasMetadata) return null;
                var reader = pe.GetMetadataReader();
                if (!reader.IsAssembly) return null;
                foreach (var handle in reader.GetAssemblyDefinition().GetCustomAttributes())
                {
                    var attribute = reader.GetCustomAttribute(handle);
                    if (attribute.Constructor.Kind != HandleKind.MemberReference) continue;
                    var parent = reader.GetMemberReference((MemberReferenceHandle)attribute.Constructor).Parent;
                    if (parent.Kind != HandleKind.TypeReference) continue;
                    var type = reader.GetTypeReference((TypeReferenceHandle)parent);
                    if (!reader.StringComparer.Equals(type.Name, "AssemblyMetadataAttribute") ||
                        !reader.StringComparer.Equals(type.Namespace, "System.Reflection")) continue;
                    var blob = reader.GetBlobReader(attribute.Value);
                    if (blob.ReadUInt16() != 1 || blob.ReadSerializedString() != key) continue;
                    var value = blob.ReadSerializedString();
                    if (!string.IsNullOrWhiteSpace(value)) return value.Trim();
                }
                return null;
            }
        }
    }
}
