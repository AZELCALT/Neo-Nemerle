using System;
using System.IO;
using System.Linq;
using System.Reflection;
using Mono.Cecil;
using Mono.Cecil.Cil;
using Nemerle.Platform;
using MA = Mono.Cecil.MethodAttributes;
using TA = Mono.Cecil.TypeAttributes;

class OwnershipStorageChecks
{
    static void Check(bool value, string message) { if (!value) throw new Exception(message); }

    static AssemblyDefinition Assembly(string name)
    {
        return AssemblyDefinition.CreateAssembly(new AssemblyNameDefinition(name, new Version(1, 0)), name, ModuleKind.Dll);
    }

    static TypeDefinition Owner(ModuleDefinition module, bool valueType, bool generic)
    {
        var type = new TypeDefinition("", generic ? "Owner`1" : "Owner", TA.Public | TA.Sealed,
            valueType ? module.ImportReference(typeof(ValueType)) : module.TypeSystem.Object);
        module.Types.Add(type);
        if (valueType) type.Attributes |= TA.SequentialLayout;
        if (generic) type.GenericParameters.Add(new GenericParameter("T", type));
        type.Fields.Add(new FieldDefinition("value", Mono.Cecil.FieldAttributes.Private,
            generic ? (TypeReference)type.GenericParameters[0] : module.TypeSystem.Int32));
        if (!valueType)
        {
            var ctor = new MethodDefinition(".ctor", MA.Public | MA.SpecialName | MA.RTSpecialName, module.TypeSystem.Void);
            var il = ctor.Body.GetILProcessor();
            il.Emit(OpCodes.Ldarg_0);
            il.Emit(OpCodes.Call, module.ImportReference(typeof(object).GetConstructor(Type.EmptyTypes)));
            il.Emit(OpCodes.Ret);
            type.Methods.Add(ctor);
        }
        return type;
    }

    static MethodDefinition Caller(ModuleDefinition module, TypeReference owner, TypeReference fieldType, bool valueType, bool isVolatile = false)
    {
        var type = new TypeDefinition("", "Caller", TA.Public | TA.Abstract | TA.Sealed, module.TypeSystem.Object);
        module.Types.Add(type);
        var method = new MethodDefinition("Run", MA.Public | MA.Static, module.TypeSystem.Int32);
        type.Methods.Add(method);
        method.Body.InitLocals = true;
        var local = new VariableDefinition(owner);
        method.Body.Variables.Add(local);
        var field = new FieldReference("value", fieldType, owner);
        var il = method.Body.GetILProcessor();
        if (valueType)
        {
            il.Emit(OpCodes.Ldloca, local); il.Emit(OpCodes.Initobj, owner);
        }
        else
        {
            var ctor = new MethodReference(".ctor", module.TypeSystem.Void, owner) { HasThis = true };
            il.Emit(OpCodes.Newobj, ctor); il.Emit(OpCodes.Stloc, local);
        }
        il.Emit(valueType ? OpCodes.Ldloca : OpCodes.Ldloc, local);
        il.Emit(OpCodes.Ldc_I4, 41);
        if (isVolatile) il.Emit(OpCodes.Volatile);
        il.Emit(OpCodes.Stfld, field);
        il.Emit(valueType ? OpCodes.Ldloca : OpCodes.Ldloc, local);
        if (isVolatile) il.Emit(OpCodes.Volatile);
        il.Emit(OpCodes.Ldflda, field); il.Emit(OpCodes.Dup); il.Emit(OpCodes.Ldind_I4);
        il.Emit(OpCodes.Ldc_I4_1); il.Emit(OpCodes.Add); il.Emit(OpCodes.Stind_I4);
        il.Emit(valueType ? OpCodes.Ldloca : OpCodes.Ldloc, local);
        if (isVolatile) il.Emit(OpCodes.Volatile);
        il.Emit(OpCodes.Ldfld, field); il.Emit(OpCodes.Ret);
        return method;
    }

    static void Patch(ClrEmission emission, ModuleDefinition module)
    {
        typeof(ClrEmission).GetMethod("PatchOwnershipStorage", BindingFlags.Instance | BindingFlags.NonPublic)
            .Invoke(emission, new object[] { module });
    }

    static void Reject(Action action, string message)
    {
        try { action(); }
        catch (TargetInvocationException error)
        {
            if (error.InnerException is InvalidOperationException) return;
            throw;
        }
        throw new Exception(message);
    }

    static void Run(AssemblyDefinition assembly)
    {
        using (var stream = new MemoryStream())
        {
            assembly.Write(stream);
            var loaded = System.Reflection.Assembly.Load(stream.ToArray());
            Check((int)loaded.GetType("Caller").GetMethod("Run").Invoke(null, null) == 42,
                "private storage did not preserve its value or managed address");
        }
    }

    static void Local(bool valueType, bool generic, bool isVolatile = false)
    {
        using (var assembly = Assembly("OwnershipLocal" + valueType + generic + isVolatile))
        {
            var module = assembly.MainModule;
            var owner = Owner(module, valueType, generic);
            if (isVolatile) owner.Fields[0].FieldType = new RequiredModifierType(
                module.ImportReference(typeof(System.Runtime.CompilerServices.IsVolatile)), owner.Fields[0].FieldType);
            TypeReference receiver = owner;
            if (generic)
            {
                var instance = new GenericInstanceType(owner);
                instance.GenericArguments.Add(module.TypeSystem.Int32); receiver = instance;
            }
            var caller = Caller(module, receiver, owner.Fields[0].FieldType, valueType, isVolatile);
            var emission = new ClrEmission();
            emission.OwnershipStorageField(null, owner.FullName, "value", valueType);
            Patch(emission, module);
            Check(owner.Fields[0].IsPrivate, "storage became public");
            Check(caller.Body.Instructions.Count(i => i.OpCode == OpCodes.Call &&
                ((MethodReference)i.Operand).Name.StartsWith("_N_ownership_storage_")) == 3, "missing storage operation");
            Check(owner.Methods.Count(m => m.Name.StartsWith("_N_ownership_storage_")) == 3, "wrong accessor count");
            if (isVolatile)
            {
                Check(!caller.Body.Instructions.Any(i => i.OpCode == OpCodes.Volatile), "volatile prefix remained on a call");
                Check(owner.Methods.Where(m => m.Name.StartsWith("_N_ownership_storage_")).All(
                    m => m.Body.Instructions.Any(i => i.OpCode == OpCodes.Volatile) ==
                        (m.Name != ClrEmission.OwnershipStorageName("ref", "value"))), "storage barrier was lost or put on an address");
            }
            // A reused type already includes its backend entries. Verify them
            // rather than duplicating methods or trusting a name collision.
            typeof(ClrEmission).GetField("reusePrevious", BindingFlags.Instance | BindingFlags.NonPublic)
                .SetValue(emission, "previous.dll");
            Patch(emission, module);
            Check(owner.Methods.Count(m => m.Name.StartsWith("_N_ownership_storage_")) == 3, "reused storage duplicated entries");
            Run(assembly);
            owner.Methods.Single(m => m.Name == ClrEmission.OwnershipStorageName("get", "value"))
                .Body.Instructions[1].OpCode = OpCodes.Ldflda;
            Reject(() => Patch(emission, module), "a generated marker allowed a tampered reused entry");
        }
    }

    static void IdentityAndReadonly()
    {
        using (var assembly = Assembly("OwnershipIdentityConsumer"))
        {
            var module = assembly.MainModule;
            var expected = new AssemblyNameReference("OwnershipVersioned", new Version(1, 0));
            var other = new AssemblyNameReference("OwnershipVersioned", new Version(2, 0));
            module.AssemblyReferences.Add(other);
            var owner = new TypeReference("", "Owner", module, other);
            var caller = Caller(module, owner, module.TypeSystem.Int32, false);
            var emission = new ClrEmission();
            emission.OwnershipStorageField(expected.FullName, owner.FullName, "value", false);
            Patch(emission, module);
            Check(caller.Body.Instructions.Count(i => i.Operand is FieldReference) == 3,
                "storage registration matched a different assembly version");
        }
        using (var assembly = Assembly("OwnershipReadonly"))
        {
            var owner = Owner(assembly.MainModule, false, false);
            owner.Fields[0].IsInitOnly = true;
            var emission = new ClrEmission();
            emission.OwnershipStorageField(null, owner.FullName, "value", false);
            Reject(() => Patch(emission, assembly.MainModule), "readonly storage acquired a writable address");
        }
    }

    static void Foreign(string folder, bool generic)
    {
        using (var producer = Assembly("OwnershipForeignProducer" + generic))
        using (var consumer = Assembly("OwnershipForeignConsumer" + generic))
        {
            var owner = Owner(producer.MainModule, false, generic);
            var emission = new ClrEmission();
            emission.OwnershipStorageField(null, owner.FullName, "value", false);
            Patch(emission, producer.MainModule);
            var path = Path.Combine(folder, producer.Name.Name + ".dll");
            producer.Write(path);
            System.Reflection.Assembly.LoadFile(Path.GetFullPath(path));
            TypeReference receiver = consumer.MainModule.ImportReference(owner);
            if (generic)
            {
                var instance = new GenericInstanceType(receiver);
                instance.GenericArguments.Add(consumer.MainModule.TypeSystem.Int32); receiver = instance;
            }
            Caller(consumer.MainModule, receiver,
                generic ? (TypeReference)owner.GenericParameters[0] : consumer.MainModule.TypeSystem.Int32, false);
            var foreign = new ClrEmission();
            foreign.OwnershipStorageField(producer.Name.FullName, owner.FullName, "value", false);
            Patch(foreign, consumer.MainModule);
            Run(consumer);
        }
    }

    static void Main(string[] args)
    {
        Local(false, false); Local(true, false); Local(false, true); Local(true, true);
        Local(false, false, true); Local(true, false, true);
        Foreign(args[0], false); Foreign(args[0], true);
        IdentityAndReadonly();
        Console.WriteLine("PASS: private ownership storage get/set/ref for classes, structs, generics and separate assemblies");
    }
}
