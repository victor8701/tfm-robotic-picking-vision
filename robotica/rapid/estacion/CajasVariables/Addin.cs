// Complemento de RobotStudio: cada caja de la simulacion con el tamano de caja.csv, y las ya depositadas se quedan
// en la mesa. Ver README.md. Entrada: AddinMain (la llama RobotStudio al cargar el complemento).
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Windows.Threading;
using ABB.Robotics.Math;
using ABB.Robotics.RobotStudio;
using ABB.Robotics.RobotStudio.Stations;

#if !NETFRAMEWORK
[assembly: System.Runtime.Versioning.TargetFramework(".NETCoreApp,Version=v10.0", FrameworkDisplayName = ".NET 10.0")]
#endif

namespace CajasVariables
{
    public class Addin
    {
        private const string NombreCaja = "CajaGrande";   // la pieza que mueven los Positioner PosCaja01..12 y agarra la pinza
        private const int NumGiros = 12;
        private const string FicheroFin = "fin_tanda.txt";   // lo escribe RAPID (MarcarFinTanda) junto a caja.csv al acabar la tanda
        private const double EsperaFinS = 3.0;              // segundos que se deja ver el resultado antes de quitar las cajas
        private const string FicheroMesa = "mesa.csv";      // la zona de la mesa de la app, que escribe RAPID junto a caja.csv
        private const string NombreMesa = "MesaDeposito";   // la mesa que dibuja el complemento con esas medidas
        private const string MesaEstacion = "mesa_marron";  // la mesa fija de la estacion, que se oculta
        private const double GruesoMesa = 0.05;             // m

        private sealed class Estado
        {
            public Station Estacion;
            public Part Caja;
            public Seguimiento Seg;
            public Matrix4 Previa = Matrix4.Identity;
            public double CentroX, CentroY, BaseZ;      // donde esta (en local) la caja original: centro en x e y y cara de abajo
            public double Largo, Ancho, Alto;           // lo que mide ahora el dibujo de la caja (m)
            public string RutaCsv;
            public string RutaFin;
            public VigilanteFin Fin;
            public DateTime CsvVisto = DateTime.MinValue;
            public List<Caja> Cajas = new List<Caja>();
            public List<GraphicComponent> Dejadas = new List<GraphicComponent>();
            public int NumDejadas;
            public DateTime MesaVista = DateTime.MinValue;
            public Vector3 Base = new Vector3(0.2, 0.2, 0.2);   // base del robot en el mundo (m); se lee del robot de la estacion
        }

        private static DispatcherTimer _timer;
        private static object _estado;   // Estado: object para no cargar los tipos de la estacion hasta que haya una
        private static readonly HashSet<string> _avisados = new HashSet<string>();

        public static void AddinMain()
        {
            Log("Cajas variables: cargado. Vigilo " + NombreCaja + " y la redimensiono con las medidas de caja.csv.");
            _timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(50) };
            _timer.Tick += delegate { Tick(); };
            _timer.Start();
        }

        // ---------------------------------------------------------------- utilidades
        private static string _fichero;

        /// <summary>Escribe en la ventana Output de RobotStudio y en %TEMP%\CajasVariables.log (con hora).</summary>
        private static void Log(string texto)
        {
            try
            {
                if (_fichero == null) { _fichero = Path.Combine(Path.GetTempPath(), "CajasVariables.log"); }
                File.AppendAllText(_fichero, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff") + "  " + texto + Environment.NewLine);
            }
            catch (Exception) { /* sin fichero de registro no se para nada */ }
            try { Logger.AddMessage(texto); } catch (Exception) { /* Output aun no disponible */ }
        }

        private static void LogUnaVez(string texto)
        {
            if (_avisados.Add(texto)) { Log(texto); }
        }

        private static Vector3 LeerVector(SmartComponent sc, string nombre)
        {
            object v = sc.Properties[nombre].Value;
            if (v is Vector3) { return (Vector3)v; }
            return Vector3.Parse(Convert.ToString(v, System.Globalization.CultureInfo.InvariantCulture));
        }

        // ---------------------------------------------------------------- arranque sobre una estacion
        private static Estado Iniciar(Station est)
        {
            var e = new Estado { Estacion = est };
            GraphicComponent gc;
            if (!est.GraphicComponents.TryGetGraphicComponent(NombreCaja, out gc) || !(gc is Part))
            {
                LogUnaVez("Cajas variables: no hay una pieza llamada " + NombreCaja + " en la estacion.");
                return e;
            }
            e.Caja = (Part)gc;

            var recogidas = new List<Pose>();
            for (int k = 1; k <= NumGiros; k++)
            {
                GraphicComponent g;
                if (!est.GraphicComponents.TryGetGraphicComponent("PosCaja" + k.ToString("00"), out g)) { continue; }
                var sc = g as SmartComponent;
                if (sc == null) { continue; }
                Vector3 pos = LeerVector(sc, "Position");
                Vector3 ori = LeerVector(sc, "Orientation");
                recogidas.Add(new Pose(pos.x, pos.y, pos.z, ori.z));
            }
            if (recogidas.Count == 0)
            {
                LogUnaVez("Cajas variables: no encuentro los Positioner PosCaja01..12.");
                e.Caja = null;
                return e;
            }
            e.Seg = new Seguimiento(recogidas);

            BoundingBox caja0 = e.Caja.GetBoundingBox(false);
            Vector3 min = caja0.min, max = caja0.max;
            e.CentroX = (min.x + max.x) / 2.0;
            e.CentroY = (min.y + max.y) / 2.0;
            e.BaseZ = min.z;
            e.Largo = max.x - min.x;
            e.Ancho = max.y - min.y;
            e.Alto = max.z - min.z;

            foreach (GraphicComponent g in est.GraphicComponents)
            {
                var robot = g as Mechanism;
                if (robot == null || !robot.Name.StartsWith("CRB")) { continue; }
                Vector4 origen = robot.Transform.GlobalMatrix.t;
                e.Base = new Vector3(origen.x, origen.y, origen.z);
            }

            e.RutaCsv = BuscarCsv();
            if (e.RutaCsv != null)
            {
                RecargarCsv(e);
                e.RutaFin = Path.Combine(Path.GetDirectoryName(e.RutaCsv), FicheroFin);
            }
            e.Fin = new VigilanteFin(MarcaFin(e), TimeSpan.FromSeconds(EsperaFinS));
            Log(string.Format("Cajas variables: {0} Positioner, caja de {1:0} x {2:0} x {3:0} mm, csv: {4}",
                recogidas.Count, (max.x - min.x) * 1000, (max.y - min.y) * 1000, (max.z - min.z) * 1000, e.RutaCsv ?? "no encontrado"));
            return e;
        }

        // ---------------------------------------------------------------- caja.csv
        private static string BuscarCsv()
        {
            string aqui = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
            string fichero = Path.Combine(aqui, "ruta_caja_csv.txt");
            if (File.Exists(fichero))
            {
                foreach (string l in File.ReadAllLines(fichero))
                {
                    if (!string.IsNullOrWhiteSpace(l)) { return l.Trim(); }
                }
            }
            string entorno = Environment.GetEnvironmentVariable("CAJAS_CSV");
            if (!string.IsNullOrWhiteSpace(entorno)) { return entorno; }

            // el caja.csv mas reciente de la carpeta HOME de algun controlador virtual de RobotStudio
            string raiz = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "RobotStudio", "Projects");
            string mejor = null;
            DateTime fecha = DateTime.MinValue;
            if (Directory.Exists(raiz))
            {
                foreach (string f in Directory.GetFiles(raiz, "caja.csv", SearchOption.AllDirectories))
                {
                    if (f.IndexOf(Path.DirectorySeparatorChar + "HOME" + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase) < 0) { continue; }
                    DateTime t = File.GetLastWriteTimeUtc(f);
                    if (t > fecha) { fecha = t; mejor = f; }
                }
            }
            return mejor;
        }

        private static bool CsvNuevo(Estado e)
        {
            if (e.RutaCsv == null || !File.Exists(e.RutaCsv)) { return false; }
            if (File.GetLastWriteTimeUtc(e.RutaCsv) == e.CsvVisto) { return false; }
            // A mano, caja.csv se reescribe con cada caja: solo la numero 1 es una tanda nueva.
            RecargarCsv(e);
            return !(e.Cajas.Count == 1 && e.Cajas[0].Numero > 1);
        }

        private static DateTime MarcaFin(Estado e)
        {
            try
            {
                return e.RutaFin != null && File.Exists(e.RutaFin) ? File.GetLastWriteTimeUtc(e.RutaFin) : DateTime.MinValue;
            }
            catch (Exception) { return DateTime.MinValue; }
        }

        private static void RecargarCsv(Estado e)
        {
            try
            {
                using (var fs = new FileStream(e.RutaCsv, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                using (var sr = new StreamReader(fs))
                {
                    e.Cajas = CajasCsv.Leer(sr.ReadToEnd());
                }
                e.CsvVisto = File.GetLastWriteTimeUtc(e.RutaCsv);
            }
            catch (Exception ex)
            {
                LogUnaVez("Cajas variables: no puedo leer " + e.RutaCsv + ": " + ex.Message);
            }
        }

        // ---------------------------------------------------------------- vigilancia
        private static void Tick()
        {
            try
            {
                // El complemento se carga al arrancar RobotStudio, antes que la estacion: hasta que haya un proyecto no se
                // toca ningun tipo de Stations.
                if (Project.ActiveProject == null) { _estado = null; return; }
                TickEstacion();
            }
            catch (Exception ex)
            {
                LogUnaVez("Cajas variables: " + ex);   // con la traza: sin ella un NullReference no dice donde
            }
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        private static void TickEstacion()
        {
            Station est = Project.ActiveProject as Station;
            if (est == null) { _estado = null; return; }
            Estado e = _estado as Estado;
            if (e == null || !ReferenceEquals(e.Estacion, est)) { e = Iniciar(est); _estado = e; }
            if (e.Caja == null || e.Seg == null) { return; }

            if (e.Fin != null && e.Fin.Actualizar(MarcaFin(e), DateTime.UtcNow)) { FinDeTanda(e); }

            ActualizarMesa(e);

            Matrix4 m = e.Caja.Transform.GlobalMatrix;
            var pose = new Pose(m.t.x, m.t.y, m.t.z, Math.Atan2(m.x.y, m.x.x));
            Evento ev = e.Seg.Actualizar(pose, delegate { return CsvNuevo(e); });
            if (!e.Seg.EnRecogida) { e.Previa = m; }
            if (ev != null) { CajaNueva(e, ev); }
        }

        /// <summary>RAPID ha marcado el fin de la tanda: se quitan las copias de la mesa y se oculta la ultima caja. La siguiente caja
        /// que se coloque (otra tanda) la vuelve a mostrar.</summary>
        private static void FinDeTanda(Estado e)
        {
            Project.UndoContext.BeginUndoStep("Fin de tanda");
            try
            {
                int copias = e.Dejadas.Count;
                BorrarDejadas(e);
                e.Caja.Visible = false;
                Log(string.Format("Cajas variables: tanda terminada: {0} cajas quitadas de la mesa y la ultima, oculta.", copias + 1));
            }
            finally
            {
                Project.UndoContext.EndUndoStep();
            }
        }

        private static void CajaNueva(Estado e, Evento ev)
        {
            Project.UndoContext.BeginUndoStep("Caja nueva");
            try
            {
                e.Caja.Visible = true;           // si la tanda anterior la dejo oculta
                if (e.Fin != null) { e.Fin.Cancelar(); }
                if (ev.NuevaTanda)
                {
                    BorrarDejadas(e);
                    RecargarCsv(e);
                }
                else if (ev.DejarCopia)
                {
                    DejarCopia(e);
                }
                if (e.Cajas.Count == 0)
                {
                    LogUnaVez("Cajas variables: caja.csv no tiene cajas; la caja se queda como esta.");
                    return;
                }
                if (ev.Indice >= e.Cajas.Count && !e.Cajas[0].AMano)
                {
                    LogUnaVez("Cajas variables: hay mas cajas colocadas que lineas en caja.csv; se repite la ultima.");
                }
                Caja c = e.Cajas[Math.Min(ev.Indice, e.Cajas.Count - 1)];
                // Si RobotStudio falla al cambiar el dibujo, la caja se queda como esta pero aun se pone en su sitio.
                try { Redimensionar(e, c); }
                catch (Exception ex) { Log("Cajas variables: no puedo cambiar el tamano de la caja: " + ex); }
                if (c.AMano) { PonerDondeDice(e, c); }
                BoundingBox queda = e.Caja.GetBoundingBox(false);
                Vector3 qmin = queda.min, qmax = queda.max;
                Log(string.Format("Cajas variables: caja {0}: {1} (en el 3D: {2:0} x {3:0} x {4:0})", ev.Indice + 1, c,
                    (qmax.x - qmin.x) * 1000, (qmax.y - qmin.y) * 1000, (qmax.z - qmin.z) * 1000));
            }
            finally
            {
                Project.UndoContext.EndUndoStep();
            }
        }

        private static void DejarCopia(Estado e)
        {
            var copia = (GraphicComponent)e.Caja.Copy();   // copia completa: se queda con su tamano aunque la original cambie
            copia.Name = "CajaDejada_" + (++e.NumDejadas);
            e.Estacion.GraphicComponents.Add(copia);
            copia.Transform.GlobalMatrix = e.Previa;
            e.Dejadas.Add(copia);
        }

        private static void BorrarDejadas(Estado e)
        {
            foreach (GraphicComponent g in e.Dejadas)
            {
                try { e.Estacion.GraphicComponents.Remove(g); }
                catch (Exception ex) { LogUnaVez("Cajas variables: no puedo quitar " + g.Name + ": " + ex.Message); }
            }
            e.Dejadas.Clear();
            e.NumDejadas = 0;
        }

        /// <summary>El Positioner la deja al principio de la cinta: aqui se le pone el giro exacto y se mueve a lo ancho de la cinta
        /// hasta X. No se toca donde esta a lo largo ni su altura: la cinta la lleva despues hasta el sensor.</summary>
        private static void PonerDondeDice(Estado e, Caja c)
        {
            Matrix4 m = e.Caja.Transform.GlobalMatrix;
            double g0 = Math.Atan2(m.x.y, m.x.x), g = c.Giro * Math.PI / 180.0;
            double x = e.Base.x + c.X / 1000.0;
            double y = m.t.y + Math.Sin(g0) * e.CentroX + Math.Cos(g0) * e.CentroY;      // el centro, donde lo dejo el Positioner
            double ox = x - (Math.Cos(g) * e.CentroX - Math.Sin(g) * e.CentroY);
            double oy = y - (Math.Sin(g) * e.CentroX + Math.Cos(g) * e.CentroY);
            e.Caja.Transform.GlobalMatrix = new Matrix4(new Vector3(ox, oy, m.t.z), new Vector3(0, 0, g));
        }

        /// <summary>Si mesa.csv ha cambiado, se vuelve a dibujar la mesa de deposito con sus medidas y se oculta la fija.</summary>
        private static void ActualizarMesa(Estado e)
        {
            if (e.RutaCsv == null) { return; }
            string ruta = Path.Combine(Path.GetDirectoryName(e.RutaCsv), FicheroMesa);
            if (!File.Exists(ruta)) { return; }
            DateTime marca = File.GetLastWriteTimeUtc(ruta);
            if (marca == e.MesaVista) { return; }
            Mesa mesa;
            try
            {
                using (var fs = new FileStream(ruta, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                using (var sr = new StreamReader(fs))
                {
                    mesa = Mesa.Leer(sr.ReadToEnd());
                }
            }
            catch (Exception ex)
            {
                LogUnaVez("Cajas variables: no puedo leer " + ruta + ": " + ex.Message);
                return;     // RAPID puede estar escribiendolo: se vuelve a intentar en el siguiente tick
            }
            e.MesaVista = marca;

            Project.UndoContext.BeginUndoStep("Mesa de deposito");
            try
            {
                GraphicComponent vieja;
                if (e.Estacion.GraphicComponents.TryGetGraphicComponent(NombreMesa, out vieja)) { e.Estacion.GraphicComponents.Remove(vieja); }
                var parte = new Part();
                parte.Name = NombreMesa;
                e.Estacion.GraphicComponents.Add(parte);
                parte.Bodies.Add(Body.CreateSolidBox(new Matrix4(new Vector3(mesa.U / 1000.0, mesa.V / 1000.0, -GruesoMesa)),
                    new Vector3(Math.Abs(mesa.Largo) / 1000.0, Math.Abs(mesa.Ancho) / 1000.0, GruesoMesa)));
                parte.Transform.GlobalMatrix = new Matrix4(
                    new Vector3(e.Base.x + mesa.X0 / 1000.0, e.Base.y + mesa.Y0 / 1000.0, e.Base.z + mesa.Z / 1000.0),
                    new Vector3(0, 0, mesa.Giro * Math.PI / 180.0));
                GraphicComponent fija;
                if (e.Estacion.GraphicComponents.TryGetGraphicComponent(MesaEstacion, out fija)) { fija.Visible = false; }
                Log(string.Format("Cajas variables: mesa de {0:0} x {1:0} mm, esquina ({2:0}, {3:0}), altura {4:0}",
                    Math.Abs(mesa.Largo), Math.Abs(mesa.Ancho), mesa.X0, mesa.Y0, mesa.Z));
            }
            finally
            {
                Project.UndoContext.EndUndoStep();
            }
        }

        /// <summary>Estira el dibujo de CajaGrande hasta largo x ancho x alto, sin mover su centro en planta ni su cara de abajo: asi
        /// no cambia donde la deja cada Positioner ni donde la para el sensor. CajaGrande es una pieza importada que solo tiene
        /// dibujo, sin solido (crearle uno da NullReference en Body.MoveToPart): se hace lo que hace Part.Scale de RobotStudio con
        /// una pieza asi, pero con un factor distinto en cada eje. Esos dos miembros no son publicos.</summary>
        private static void Redimensionar(Estado e, Caja c)
        {
            double l = c.Largo / 1000.0, a = c.Ancho / 1000.0, h = c.Alto / 1000.0;
            double sx = l / e.Largo, sy = a / e.Ancho, sz = h / e.Alto;
            if (Math.Abs(sx - 1) < 1e-6 && Math.Abs(sy - 1) < 1e-6 && Math.Abs(sz - 1) < 1e-6) { return; }
            var estirar = new Matrix4(new Vector4(sx, 0, 0, 0), new Vector4(0, sy, 0, 0), new Vector4(0, 0, sz, 0),
                new Vector4((1 - sx) * e.CentroX, (1 - sy) * e.CentroY, (1 - sz) * e.BaseZ, 1));

            const BindingFlags todos = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
            PropertyInfo forma = typeof(Part).GetProperty("Shape", todos);
            MethodInfo avisar = typeof(Part).GetMethod("OnShapeModified", todos, null, Type.EmptyTypes, null);
            MethodInfo aplicar = forma == null ? null : BuscarMetodo(forma.PropertyType, "ApplyTransform", typeof(int), typeof(Matrix4));
            if (aplicar == null || avisar == null)
            {
                throw new MissingMethodException("esta version de RobotStudio no tiene Part.Shape.ApplyTransform u OnShapeModified");
            }
            aplicar.Invoke(forma.GetValue(e.Caja, null), new object[] { -1, estirar });
            avisar.Invoke(e.Caja, null);
            e.Largo = l;
            e.Ancho = a;
            e.Alto = h;
        }

        private static MethodInfo BuscarMetodo(Type tipo, string nombre, params Type[] args)
        {
            MethodInfo m = tipo.GetMethod(nombre, args);
            if (m != null) { return m; }
            foreach (Type padre in tipo.GetInterfaces())
            {
                m = padre.GetMethod(nombre, args);
                if (m != null) { return m; }
            }
            return null;
        }
    }
}
